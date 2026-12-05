import argparse
import hashlib
import json
from pathlib import Path

import pytest

from scripts.run_educoqa_benchmark import (
    build_command,
    find_meta,
    find_metrics,
    parse_methods,
    validate_source,
)


def spec_for(dataset: Path) -> dict:
    return {
        "dataset_path": dataset.name,
        "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "source_revision": "abc123",
        "max_samples": 1000,
        "sample_seed": 42,
        "ks": "1,10,20",
        "error_k": 20,
        "bm25_k1": 1.5,
        "bm25_b": 0.75,
        "fusion": "alpha",
        "alpha": 0.7,
    }


def test_build_hybrid_command_uses_pinned_protocol(tmp_path: Path) -> None:
    dataset = tmp_path / "EduCoQA.csv"
    dataset.write_text("qid,question,answer,context\n", encoding="utf-8")
    command = build_command(
        "hybrid",
        python=Path("/venv/bin/python"),
        dataset=dataset,
        output_dir=tmp_path / "out",
        spec=spec_for(dataset),
        dense_backend="sbert",
        dense_model="intfloat/multilingual-e5-large",
        force=False,
    )

    assert command[1:3] == ["-m", "vi_retrieval_eval.cli"]
    assert command[command.index("--method") + 1] == "dense+bm25"
    assert command[command.index("--fusion") + 1] == "alpha"
    assert command[command.index("--alpha") + 1] == "0.7"
    assert command[command.index("--sbert-model") + 1] == "intfloat/multilingual-e5-large"
    assert "--normalize-all" not in command
    assert command[command.index("--bm25-k1") + 1] == "1.5"


def test_validate_source_rejects_checksum_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dataset = tmp_path / "EduCoQA.csv"
    dataset.write_text("qid,question,answer,context\n", encoding="utf-8")
    spec = spec_for(dataset)
    spec["dataset_sha256"] = "0" * 64
    monkeypatch.setattr("scripts.run_educoqa_benchmark.git_revision", lambda _: "abc123")
    monkeypatch.setattr("scripts.run_educoqa_benchmark.git_dirty", lambda _: False)

    with pytest.raises(ValueError, match="checksum"):
        validate_source(tmp_path, spec)


def test_parse_methods_rejects_unknown_method() -> None:
    with pytest.raises(argparse.ArgumentTypeError, match="giá trị sai"):
        parse_methods("bm25,rerank")


def test_find_metrics_requires_one_result(tmp_path: Path) -> None:
    metrics_dir = tmp_path / "EduCoQA" / "bm25"
    metrics_dir.mkdir(parents=True)
    expected = {"MRR@10": 0.23}
    (metrics_dir / "metrics.json").write_text(json.dumps(expected), encoding="utf-8")

    path, metrics = find_metrics(tmp_path)

    assert path == metrics_dir / "metrics.json"
    assert metrics == expected


def test_find_meta_records_actual_rows(tmp_path: Path) -> None:
    meta_dir = tmp_path / "EduCoQA" / "statistics" / "sample"
    meta_dir.mkdir(parents=True)
    expected = {"num_rows_sampled": 511}
    (meta_dir / "meta.json").write_text(json.dumps(expected), encoding="utf-8")

    _, meta = find_meta(tmp_path)

    assert meta == expected


def test_pinned_checkout_and_dataset_validate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dataset = tmp_path / "EduCoQA.csv"
    dataset.write_text("qid,question,answer,context\n", encoding="utf-8")
    spec = spec_for(dataset)
    monkeypatch.setattr("scripts.run_educoqa_benchmark.git_revision", lambda _: "abc123")
    monkeypatch.setattr("scripts.run_educoqa_benchmark.git_dirty", lambda _: False)

    assert validate_source(tmp_path, spec) == dataset


def test_validate_source_rejects_dirty_vire(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dataset = tmp_path / "EduCoQA.csv"
    dataset.write_text("qid,question,answer,context\n", encoding="utf-8")
    spec = spec_for(dataset)
    monkeypatch.setattr("scripts.run_educoqa_benchmark.git_revision", lambda _: "abc123")
    monkeypatch.setattr("scripts.run_educoqa_benchmark.git_dirty", lambda _: True)

    with pytest.raises(ValueError, match="checkout sạch"):
        validate_source(tmp_path, spec)
