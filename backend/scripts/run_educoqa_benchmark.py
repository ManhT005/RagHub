"""Run the pinned ViRE EduCoQA retrieval benchmark and record provenance."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
DEFAULT_SPEC = BACKEND_ROOT / "benchmarks/educoqa-vire.json"
METHODS = {"bm25": "bm25", "dense": "dense", "hybrid": "dense+bm25"}
DISPLAY_METRICS = ("Precision@1", "Recall@10", "MRR@10", "nDCG@10", "Recall@20")
ENV_PACKAGES = (
    "vi-retrieval-eval",
    "numpy",
    "pandas",
    "scipy",
    "scikit-learn",
    "rank-bm25",
    "faiss-cpu",
    "tiktoken",
    "tqdm",
    "sentence-transformers",
    "torch",
    "transformers",
    "accelerate",
    "huggingface-hub",
    "safetensors",
    "einops",
    "tokenizers",
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_revision(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def git_dirty(path: Path) -> bool:
    result = subprocess.run(
        ["git", "-C", str(path), "status", "--porcelain"],
        check=True,
        capture_output=True,
        text=True,
    )
    return bool(result.stdout.strip())


def runtime_environment(python: Path) -> dict:
    code = f"""
import importlib.metadata as metadata
import json
import platform
packages = {{}}
for name in {ENV_PACKAGES!r}:
    try:
        packages[name] = metadata.version(name)
    except metadata.PackageNotFoundError:
        packages[name] = None
print(json.dumps({{"python": platform.python_version(), "packages": packages}}))
"""
    result = subprocess.run([str(python), "-c", code], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def validate_environment(environment: dict, constraints_path: Path, require_dense: bool) -> None:
    constraints = {}
    for line in constraints_path.read_text(encoding="utf-8").splitlines():
        value = line.strip()
        if value and not value.startswith("#"):
            package, version = value.split("==", maxsplit=1)
            constraints[package.lower()] = version
    installed = environment["packages"]
    mismatches = {
        package: (version, constraints[package])
        for package, version in installed.items()
        if version is not None and package in constraints and version != constraints[package]
    }
    if mismatches:
        raise ValueError(f"Dependency không khớp constraints: {mismatches}")
    if require_dense:
        missing = [
            package
            for package in ("sentence-transformers", "torch", "transformers")
            if installed.get(package) is None
        ]
        if missing:
            raise ValueError(f"Thiếu dependency cho dense/hybrid: {', '.join(missing)}")


def validate_source(vire_dir: Path, spec: dict) -> Path:
    dataset = vire_dir / spec["dataset_path"]
    if not dataset.is_file():
        raise ValueError(f"Không tìm thấy dataset: {dataset}")
    revision = git_revision(vire_dir)
    if revision != spec["source_revision"]:
        raise ValueError(f"ViRE revision không khớp: {revision}; cần {spec['source_revision']}")
    if git_dirty(vire_dir):
        raise ValueError("ViRE checkout có thay đổi; cần checkout sạch để tái lập kết quả")
    actual_hash = sha256(dataset)
    if actual_hash != spec["dataset_sha256"]:
        raise ValueError(
            f"EduCoQA checksum không khớp: {actual_hash}; cần {spec['dataset_sha256']}"
        )
    return dataset


def parse_methods(value: str) -> list[str]:
    methods = [item.strip() for item in value.split(",") if item.strip()]
    invalid = sorted(set(methods) - METHODS.keys())
    if not methods or invalid:
        raise argparse.ArgumentTypeError(
            "--methods chỉ nhận bm25,dense,hybrid; giá trị sai: " + ",".join(invalid)
        )
    return list(dict.fromkeys(methods))


def build_command(
    method: str,
    *,
    python: Path,
    dataset: Path,
    output_dir: Path,
    spec: dict,
    dense_backend: str,
    dense_model: str,
    force: bool,
) -> list[str]:
    command = [
        str(python),
        "-m",
        "vi_retrieval_eval.cli",
        "--csv",
        str(dataset),
        "--output-dir",
        str(output_dir),
        "--method",
        METHODS[method],
        "--max-samples",
        str(spec["max_samples"]),
        "--sample-seed",
        str(spec["sample_seed"]),
        "--prefer-unique",
        "--dedup",
        "--bm25-k1",
        str(spec["bm25_k1"]),
        "--bm25-b",
        str(spec["bm25_b"]),
        "--ks",
        spec["ks"],
        "--error-k",
        str(spec["error_k"]),
        "--progress",
    ]
    if method in {"dense", "hybrid"}:
        model_flag = {
            "sbert": "--sbert-model",
            "llm": "--sbert-model",
            "gemini": "--gemini-model",
            "openai": "--embed-model",
        }[dense_backend]
        command.extend(["--dense-backend", dense_backend, model_flag, dense_model])
    if method == "hybrid":
        command.extend(["--fusion", spec["fusion"], "--alpha", str(spec["alpha"])])
    if force:
        command.append("--force")
    return command


def find_metrics(output_dir: Path) -> tuple[Path, dict]:
    matches = list(output_dir.glob("**/metrics.json"))
    if len(matches) != 1:
        raise RuntimeError(f"Cần đúng 1 metrics.json trong {output_dir}, tìm thấy {len(matches)}")
    return matches[0], read_json(matches[0])


def find_meta(output_dir: Path) -> tuple[Path, dict]:
    matches = list(output_dir.glob("**/statistics/**/meta.json"))
    if len(matches) != 1:
        raise RuntimeError(f"Cần đúng 1 meta.json trong {output_dir}, tìm thấy {len(matches)}")
    return matches[0], read_json(matches[0])


def write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_report(output_dir: Path, summary: dict) -> None:
    bm25 = next((run for run in summary["runs"] if run["method"] == "bm25"), None)
    reference = summary["published_reference"]["bm25_mrr_at_10"]
    delta = bm25["metrics"]["MRR@10"] - reference if bm25 else None
    lines = [
        "# EduCoQA retrieval benchmark",
        "",
        f"- ViRE revision: `{summary['vire_revision']}`",
        f"- Dataset SHA-256: `{summary['dataset_sha256']}`",
        f"- Dữ liệu thực tế: {summary['actual_rows']} hàng "
        f"(cap {summary['max_samples']}, seed {summary['sample_seed']})",
        f"- License: {summary['dataset_license']} — chỉ dùng phi thương mại",
        f"- Python: {summary['runtime_environment']['python']}",
        f"- Nguồn: {summary['source_repository']}",
        f"- Bài báo: {summary['paper_url']}",
        "",
        "| Method | P@1 | Recall@10 | MRR@10 | nDCG@10 | Recall@20 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for run in summary["runs"]:
        values = [run["metrics"].get(key) for key in DISPLAY_METRICS]
        cells = ["—" if value is None else f"{value * 100:.2f}%" for value in values]
        lines.append(f"| {run['method']} | " + " | ".join(cells) + " |")
    if delta is not None:
        lines.extend(
            [
                "",
                f"> MRR@10 BM25 công bố: {reference * 100:.2f}%; lần chạy này chênh "
                f"{delta * 100:+.2f} điểm phần trăm. ViRE chưa có lockfile nên cần đọc "
                "cùng metadata dependency trước khi kết luận.",
            ]
        )
    lines.extend(
        [
            "",
            "Kết quả này là benchmark retrieval bên ngoài, không thay thế release gate HaUI.",
            "",
        ]
    )
    temporary = output_dir / "report.md.tmp"
    temporary.write_text("\n".join(lines), encoding="utf-8")
    temporary.replace(output_dir / "report.md")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vire-dir", type=Path, required=True)
    parser.add_argument("--vire-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--methods", type=parse_methods, default=["bm25"])
    parser.add_argument(
        "--dense-backend", choices=["sbert", "llm", "gemini", "openai"], default=None
    )
    parser.add_argument("--dense-model")
    parser.add_argument("--accept-noncommercial-license", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    spec = read_json(args.spec.resolve())
    if not args.accept_noncommercial_license:
        raise SystemExit(
            "EduCoQA dùng CC BY-NC 4.0. Thêm --accept-noncommercial-license sau khi xác nhận."
        )
    dataset = validate_source(args.vire_dir.resolve(), spec)
    dense_backend = args.dense_backend or spec["dense_backend"]
    dense_model = args.dense_model or spec["dense_model"]
    if (
        args.dense_backend
        and args.dense_backend != spec["dense_backend"]
        and not args.dense_model
        and any(method != "bm25" for method in args.methods)
    ):
        raise SystemExit("Khi đổi --dense-backend, cần truyền rõ --dense-model")
    output_dir = args.output_dir.resolve()
    created_at = datetime.now(UTC)
    execution_id = f"{created_at.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:12]}"
    run_root = output_dir / "runs" / execution_id
    commands = {
        method: build_command(
            method,
            python=args.vire_python.resolve(),
            dataset=dataset,
            output_dir=run_root / method,
            spec=spec,
            dense_backend=dense_backend,
            dense_model=dense_model,
            force=args.force,
        )
        for method in args.methods
    }
    if args.dry_run:
        print(json.dumps(commands, ensure_ascii=False, indent=2))
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)
    run_root.mkdir(parents=True, exist_ok=False)
    status_path = run_root / "status.json"
    write_json(
        status_path,
        {"execution_id": execution_id, "status": "running", "created_at": created_at.isoformat()},
    )
    environment = runtime_environment(args.vire_python.resolve())
    constraints_path = REPO_ROOT / spec["constraints_path"]
    validate_environment(
        environment,
        constraints_path,
        require_dense=any(method != "bm25" for method in args.methods),
    )
    runs = []
    try:
        for method, command in commands.items():
            run_dir = run_root / method
            run_dir.mkdir(parents=True, exist_ok=True)
            started = time.perf_counter()
            with (run_dir / "run.log").open("w", encoding="utf-8") as log:
                subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT)
            elapsed_seconds = time.perf_counter() - started
            metrics_path, metrics = find_metrics(run_dir)
            meta_path, meta = find_meta(run_dir)
            runs.append(
                {
                    "method": method,
                    "command": command,
                    "metrics_path": str(metrics_path.relative_to(output_dir)),
                    "meta_path": str(meta_path.relative_to(output_dir)),
                    "actual_rows": meta["num_rows_sampled"],
                    "elapsed_seconds": elapsed_seconds,
                    "metrics": metrics,
                }
            )
    except Exception as exc:
        write_json(
            status_path,
            {"execution_id": execution_id, "status": "failed", "error_type": type(exc).__name__},
        )
        raise

    summary = {
        "schema_version": 1,
        "execution_id": execution_id,
        "created_at": created_at.isoformat(),
        "raghub_revision": git_revision(REPO_ROOT),
        "raghub_worktree_dirty": git_dirty(REPO_ROOT),
        "runner_sha256": sha256(Path(__file__).resolve()),
        "spec_sha256": sha256(args.spec.resolve()),
        "vire_revision": spec["source_revision"],
        "dataset_sha256": spec["dataset_sha256"],
        "dataset_license": spec["dataset_license"],
        "max_samples": spec["max_samples"],
        "actual_rows": runs[0]["actual_rows"],
        "sample_seed": spec["sample_seed"],
        "protocol_source": spec["protocol_source"],
        "constraints_path": spec["constraints_path"],
        "constraints_sha256": sha256(constraints_path),
        "dense_backend": dense_backend,
        "dense_model": dense_model,
        "runtime_environment": environment,
        "source_repository": spec["source_repository"],
        "paper_url": spec["paper_url"],
        "license_url": spec["license_url"],
        "published_reference": spec["published_reference"],
        "runs": runs,
    }
    write_json(run_root / "summary.json", summary)
    write_json(output_dir / "summary.json", summary)
    write_report(run_root, summary)
    write_report(output_dir, summary)
    write_json(
        status_path,
        {"execution_id": execution_id, "status": "succeeded", "created_at": created_at.isoformat()},
    )
    print(f"Đã ghi benchmark vào {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
