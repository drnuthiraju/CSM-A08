
import pandas as pd
from pathlib import Path

from evaluation.retrieval_eval import (
    score_retrieval_instance,
    evaluate_retrieval,
)
from evaluation.metrics import (
    compute_run_metrics,
    save_evaluation_run,
)


def test_agent_input_has_no_gold_patch_leakage():
    csv_path = Path(
        "expermiments/experiments/M1/dataset/agent_input/selected_tasks.csv"
    )

    assert csv_path.exists()

    df = pd.read_csv(csv_path)

    assert len(df) == 15

    forbidden = {
        "patch",
        "test_patch",
        "FAIL_TO_PASS",
        "PASS_TO_PASS",
    }

    assert forbidden.isdisjoint(set(df.columns))


def test_retrieval_metrics_math():
    result = score_retrieval_instance(
        ["a.py", "b.py", "c.py"],
        ["b.py", "d.py"],
        k=3,
    )

    assert result["hit"] == 1.0
    assert result["recall"] == 0.5
    assert result["precision"] == 1 / 3
    assert result["rr"] == 0.5

    aggregate = evaluate_retrieval(
        {"t1": ["a.py", "b.py"]},
        {"t1": ["b.py"]},
        k=2,
    )

    assert aggregate["recall@2"] == 1.0
    assert aggregate["hit@2"] == 1.0


def test_run_metrics_and_manifest(tmp_path):
    rows = [
        {
            "instance_id": "t1",
            "patch_applied": True,
            "resolved": True,
            "f2p_total": 2,
            "f2p_passed": 2,
            "p2p_total": 10,
            "p2p_failed": 0,
        },
        {
            "instance_id": "t2",
            "patch_applied": True,
            "resolved": False,
            "f2p_total": 1,
            "f2p_passed": 0,
            "p2p_total": 5,
            "p2p_failed": 1,
        },
    ]

    metrics = compute_run_metrics(rows)

    assert metrics["apply_rate"] == 1.0
    assert metrics["resolve_rate"] == 0.5
    assert metrics["f2p_pass_rate"] == 0.6667
    assert metrics["p2p_regression_rate"] == 0.0667

    output_dir = save_evaluation_run(
        "test_run",
        {"seed": 42},
        rows,
        output_root=str(tmp_path),
    )

    assert (output_dir / "summary.json").exists()
    assert (output_dir / "metrics.csv").exists()

    summary = pd.read_json(
        output_dir / "summary.json",
        typ="series",
    )

    assert summary["run_id"] == "test_run"
    assert summary["config"]["seed"] == 42
