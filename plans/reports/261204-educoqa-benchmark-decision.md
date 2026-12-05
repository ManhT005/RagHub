# EduCoQA benchmark decision

Date: 2026-12-04

## Problem

Current HaUI retrieval benchmark is not yet a reliable quality gate:

- 16 answerable cases, 4 negative cases.
- Evidence labels remain draft and have not received domain review.
- Local reranking completed only 3/20 requests; 17/20 degraded to fusion fallback.
- Current corpus and question bank differ from the earlier HaUI benchmark, so headline scores are not directly comparable.

Need a reproducible Vietnamese benchmark for comparing BM25, dense, hybrid, embedding, and reranking configurations without confusing model quality with HaUI-specific labeling quality.

## Options evaluated

### HaUI-only benchmark

Pros: closest to production documents and user intent; exercises temporal conflicts, tables, chunking, and admissions terminology.

Cons: labels are expensive to review; current sample is too small; UUID-only evidence can omit equivalent supporting chunks.

### Public benchmark only

Pros: reproducible; comparable with published baselines; larger and less coupled to the current index.

Cons: cannot validate production corpus parsing, chunking, version conflicts, answer abstention, or HaUI-specific behavior.

### Two-tier benchmark

Pros: public benchmark supports fair model/retriever comparison; HaUI benchmark remains the product acceptance suite.

Cons: two suites must be maintained and reported separately.

## Decision

Adopt **ViRE EduCoQA** as the external retrieval benchmark.

Keep the HaUI benchmark as a separate product-domain suite. Do not combine EduCoQA and HaUI metrics into one aggregate score.

Rationale:

- Native Vietnamese education-counseling queries are closer to RagHub's current HaUI use case than translated open-domain QA.
- ViRE provides a shared BM25, dense, and hybrid evaluation protocol with ranking metrics and per-query failure exports.
- Published results show conversational education retrieval remains difficult, making EduCoQA useful for discriminating configurations.
- The dataset is CC BY-NC 4.0; verify intended use remains evaluation/research and preserve attribution.

## Evaluation design

### External track: EduCoQA

- Freeze dataset version, checksum, sampling seed, normalization, and candidate corpus.
- Establish BM25, current dense embedding, and current hybrid retrieval baselines.
- Measure Recall@10/20, MRR@10, nDCG@10, and per-query failures.
- Compare reranking only after candidate retrieval is fixed and reranker completion is stable.
- Report latency separately from ranking quality.

### Product track: HaUI Golden

- Expand to 150-250 independently reviewed question families.
- Split calibration/holdout by family, not paraphrase.
- Label expected facts and all acceptable supporting chunks with graded relevance.
- Cover temporal/version conflicts, multi-chunk and multi-document answers, tables, noisy/no-diacritic queries, ambiguity, refusal, and prompt injection.
- Measure pre-rerank Recall@20, post-rerank Recall/MRR/nDCG@5, answerability errors, citation support, fact recall, and latency.

## Risks

- Optimizing only for EduCoQA may overfit a public benchmark and regress HaUI behavior.
- EduCoQA's non-commercial license may constrain redistribution or commercial benchmark packaging.
- Existing RagHub runner uses runtime chunk UUIDs; an adapter is needed to preserve EduCoQA qrels and corpus IDs.
- Reranker fallback must be treated as an operational failure, not silently averaged into reranked quality.

## Success criteria

- Reproducible EduCoQA run from a pinned dataset snapshot.
- Same corpus and qrels across BM25, dense, hybrid, and reranked comparisons.
- Reranker success rate at least 99% before quality claims.
- Results include per-query failures and confidence intervals, not only averages.
- HaUI release decisions continue to depend on the reviewed HaUI holdout suite.

Bootstrap confidence intervals are deferred until stable BM25, dense, and hybrid runs
exist. The phase-one runner emits point metrics and full provenance only; those point
estimates must not be interpreted as a statistically qualified release gate.

## Next steps

1. Review EduCoQA license and pin dataset revision/checksum.
2. Define the adapter from EduCoQA question-context pairs/qrels to RagHub evaluation inputs.
3. Run BM25, current dense, and current hybrid baselines without reranking.
4. Stabilize reranker capacity and rerun paired comparisons.
5. Continue domain review and expansion of HaUI Golden independently.

