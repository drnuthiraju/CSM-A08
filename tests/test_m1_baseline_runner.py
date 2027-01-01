import json
from pathlib import Path

from evaluation.baseline_runner import run_m1_week3_baseline


def test_m1_week3_baseline_runner(tmp_path):
    summary = run_m1_week3_baseline(top_k=5, seed=42, output_root=str(tmp_path))
    run_dir = Path(summary["run_dir"])

    assert summary["num_tasks"] == 15
    assert 0.0 <= summary["hit@5"] <= 1.0
    assert 0.0 <= summary["recall@5"] <= 1.0
    assert Path(summary["gold_jsonl"]).exists()
    assert (run_dir / "summary.json").exists()
    assert (run_dir / "metrics.csv").exists()
    assert (run_dir / "retrieval_summary.json").exists()

    # A retrieval-only baseline must not report any applied patches.
    manifest = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    assert manifest["metrics"]["total_tasks"] == 15
    assert manifest["metrics"]["patches_applied"] == 0
