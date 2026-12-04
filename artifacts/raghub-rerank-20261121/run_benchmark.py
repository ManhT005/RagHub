"""Read-only paired benchmark of the deployed retrieval use case.

Run inside the deployed API image with its runtime environment. Inputs and
outputs are temporary files; workspace configuration is never modified.
"""
import asyncio
import hashlib
import json
import math
import random
import re
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from elasticsearch import AsyncElasticsearch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.composition.retrieval import retrieval_use_case
from app.core.config import get_settings
from app.infrastructure.persistence.readiness import DocumentReadinessAdapter
from app.infrastructure.providers import ProviderResolverAdapter
from app.infrastructure.redis.query_quota import QueryQuota
from app.infrastructure.rerank import WorkspaceRerankResolver
from app.infrastructure.retrieval_mapping import chunk_from_hit
from app.modules.ai_providers.resolver import ProviderResolver
from app.modules.workspaces.models import Workspace
from raghub_core.domain.embedding.quota import estimate_tokens
from raghub_core.domain.evaluation.metrics import hit_at_k, mrr_at_k, ndcg_at_k, recall_at_k
from raghub_core.domain.retrieval.hybrid import normalize_query
from raghub_core.domain.retrieval.models import RetrievalScope

WORKSPACE_ID = UUID("1ae44a74-bf01-4cbf-9077-24916c42afb5")
OUTPUT = Path("/tmp/raghub-paired-benchmark.json")
SPEC = Path("/tmp/raghub-benchmark-spec.json")


def percentile(values, q):
    values = sorted(values)
    return values[max(0, math.ceil(len(values) * q) - 1)] if values else None


class Timings:
    def __init__(self):
        self.values = {}

    def timing(self, stage, duration_ms, labels):
        self.values[stage] = self.values.get(stage, 0) + duration_ms

    def counter(self, *args, **kwargs):
        pass


def normalized(text):
    return re.sub(r"\s+", " ", text).casefold()


async def main():
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            workspace = await session.scalar(select(Workspace).where(
                Workspace.id == WORKSPACE_ID, Workspace.deleted_at.is_(None)))
            assert workspace and workspace.slug == "raghub"
            before = dict(workspace.rerank_config)
            scope = RetrievalScope(workspace.organization_id, workspace.id)
            providers = ProviderResolver(session)
            runtime = await ProviderResolverAdapter(providers).resolve_embedding(scope)
            client = AsyncElasticsearch(settings.elasticsearch_url)
            try:
                response = await client.search(index=runtime.index_name, size=10000,
                    query={"bool": {"filter": [
                        {"term": {"organization_id": str(scope.organization_id)}},
                        {"term": {"workspace_id": str(scope.workspace_id)}},
                        {"term": {"retrievable": True}}]}},
                    source=["chunk_id", "document_id", "document_version_id", "source_name", "content", "heading", "chunk_index"])
                raw = [hit["_source"] for hit in response["hits"]["hits"]]
                assert len(raw) == response["hits"]["total"]["value"], "Snapshot exceeds export bound"
                ready = await DocumentReadinessAdapter(session).filter_ready(scope, [chunk_from_hit({**c, "score": 0.0}) for c in raw])
                ready_ids = {str(c.chunk_id) for c in ready}
                corpus = [c for c in raw if str(c["chunk_id"]) in ready_ids]
                content_digest = hashlib.sha256(json.dumps(sorted(corpus, key=lambda c: c["chunk_id"]), sort_keys=True).encode()).hexdigest()
            finally:
                await client.close()
            cases = []
            for i, (question, anchors) in enumerate(json.loads(SPEC.read_text()), 1):
                evidence = [c for c in corpus if all(normalized(a) in normalized(c["content"]) for a in anchors)]
                assert evidence, f"Missing pre-run evidence for question {i}"
                cases.append({"id": f"raghub-{i:03}", "question": question,
                    "evidence_anchors": anchors, "supporting_chunk_ids": [str(c["chunk_id"]) for c in evidence],
                    "supporting_sources": sorted({c["source_name"] for c in evidence}),
                    "evidence": [{"chunk_id": c["chunk_id"], "source": c["source_name"], "content": c["content"]} for c in evidence]})
            report = {"created_at": datetime.now(UTC).isoformat(), "workspace_id": str(workspace.id),
                "workspace": workspace.name, "index_name": runtime.index_name,
                "index_version": str(workspace.active_embedding_index_version_id),
                "embedding_fingerprint": runtime.fingerprint, "dimension": runtime.dimension,
                "corpus_sha256": content_digest, "ready_documents": len({c.document_id for c in ready}),
                "ready_chunks": len(ready), "dataset_status": "draft_anchor_labels_not_human_reviewed",
                "cases": cases, "repetitions": 2, "rows": [],
                "workspace_rerank_config": before, "runtime_settings": {k: getattr(settings, k) for k in (
                    "rag_hardware_profile", "rag_retrieval_candidates", "rag_rrf_k", "rag_max_chunks_per_document",
                    "rag_rerank_source_count", "rag_adaptive_rerank_enabled", "rag_relevance_gate_enabled",
                    "rag_evidence_selection_enabled", "rag_neighbor_expansion_enabled")},
                "latency_note": "Warm retrieval use-case only; query embedding generated once per question and reused for both modes. No chat generation, HTTP or LLM latency included."}
            def save():
                OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2))
            save()  # Freeze labels before observing any retrieval results.
            local_runtime = await WorkspaceRerankResolver(session, providers).resolve_rerank(scope)
            assert local_runtime and hasattr(local_runtime.provider, "adapter"), "Workspace must select the local reranker"
            adapter = local_runtime.provider.adapter
            mark = time.perf_counter()
            await asyncio.to_thread(adapter._load)
            await adapter.scores("kiểm tra", ["đoạn kiểm tra"])
            report["model_warmup_ms"] = (time.perf_counter() - mark) * 1000
            report["effective_rerank_candidates"] = min(local_runtime.candidate_limit,
                settings.rag_rerank_source_count if settings.rag_hardware_profile != "custom" else 200)
            print(f"Frozen {len(cases)} questions, {len(ready)} chunks; local model warmed", flush=True)
            quota = QueryQuota(settings)
            embeddings = {}
            embedding_ms = []
            for i, case in enumerate(cases, 1):
                query = normalize_query(case["question"])
                mark = time.perf_counter()
                if runtime.quota_scope:
                    await quota.acquire(scope=runtime.quota_scope, tokens=estimate_tokens(len(query)), background=False)
                vector = await runtime.provider.embed_query(query)
                assert len(vector) == runtime.dimension and all(math.isfinite(v) for v in vector)
                embeddings[query] = vector
                embedding_ms.append((time.perf_counter() - mark) * 1000)
                print(f"Embedding {i}/{len(cases)}", flush=True)
            async def embed_cached(query):
                return embeddings[query]
            cached_runtime = replace(runtime, provider=SimpleNamespace(embed_query=embed_cached))
            async def resolve_cached(_scope):
                assert _scope == scope
                return cached_runtime
            rng = random.Random(71)
            for repeat in range(2):
                for case in cases:
                    modes = ["off", "on"]
                    rng.shuffle(modes)
                    for mode in modes:
                        use_case = retrieval_use_case(session)
                        use_case.providers = SimpleNamespace(resolve_embedding=resolve_cached)
                        use_case.quota = None  # Actual cloud embedding quota already reserved once above.
                        if mode == "off":
                            use_case.rerank_resolver = None
                            use_case.rerank = None
                        telemetry = Timings()
                        statuses = []
                        use_case.telemetry = telemetry
                        use_case.on_rerank_status = statuses.append
                        mark = time.perf_counter()
                        try:
                            hits = await use_case.retrieve(scope, case["question"], 5)
                            elapsed = (time.perf_counter() - mark) * 1000
                            ids = [str(c.chunk_id) for c in hits]
                            expected = set(case["supporting_chunk_ids"])
                            row = {"case_id": case["id"], "repeat": repeat + 1, "mode": mode,
                                "chunk_ids": ids, "sources": [c.source_name for c in hits],
                                "hit@5": hit_at_k(ids, expected), "recall@5": recall_at_k(ids, expected),
                                "mrr@5": mrr_at_k(ids, expected), "ndcg@5": ndcg_at_k(ids, {key: 1 for key in expected}),
                                "elapsed_ms": elapsed, "rerank_status": statuses,
                                "stage_ms": telemetry.values, "error": None}
                        except Exception as exc:
                            row = {"case_id": case["id"], "repeat": repeat + 1, "mode": mode,
                                "error": type(exc).__name__, "elapsed_ms": (time.perf_counter() - mark) * 1000,
                                "rerank_status": statuses}
                        report["rows"].append(row)
                    save()
                    print(f"Repeat {repeat + 1}/2 {case['id']} complete", flush=True)
            report["embedding_p50_ms"] = percentile(embedding_ms, .5)
            report["embedding_p95_ms"] = percentile(embedding_ms, .95)
            report["summary"] = {}
            for mode in ("off", "on"):
                rows = [r for r in report["rows"] if r["mode"] == mode]
                success = [r for r in rows if not r["error"]]
                report["summary"][mode] = {"requests": len(rows), "errors": len(rows) - len(success),
                    **{metric: sum(r[metric] for r in success) / len(success) if success else None
                       for metric in ("hit@5", "recall@5", "mrr@5", "ndcg@5")},
                    "p50_ms": percentile([r["elapsed_ms"] for r in rows], .5),
                    "p95_ms": percentile([r["elapsed_ms"] for r in rows], .95),
                    "fallbacks": sum(any(s.startswith("DEGRADED") for s in r["rerank_status"]) for r in rows),
                    "rerank_ok": sum("OK" in r["rerank_status"] for r in rows)}
            session.expire(workspace)
            await session.refresh(workspace)
            report["workspace_config_unchanged"] = workspace.rerank_config == before
            report["index_unchanged"] = str(workspace.active_embedding_index_version_id) == report["index_version"]
            save()
            print(json.dumps(report["summary"], ensure_ascii=False), flush=True)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
