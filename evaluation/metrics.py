
"""
M1.4 - Metrics and Reproducibility Harness for MAGIS.

Calculates benchmark metrics and saves reproducible evaluation runs.
"""

import json
import random
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def set_reproducible_seed(seed: int = 42) -> int:
    """
    Set the random seed to make experiments reproducible.

    Returns the seed used for the experiment.
    """
    random.seed(seed)
    return seed


def get_git_commit_sha() -> str:
    """
    Get the current Git commit SHA.

    Returns 'unknown' if Git information is unavailable.
    """
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            text=True
        ).strip()
    except Exception:
        return "unknown"


def compute_run_metrics(task_results: list[dict]) -> dict:
    """
    Calculate apply, resolve, fail-to-pass and regression metrics.

    Each task result should contain:
    patch_applied, resolved, f2p_total, f2p_passed,
    p2p_total and p2p_failed.
    """
    total = len(task_results)

    if total == 0:
        return {
            "total_tasks": 0,
            "patches_applied": 0,
            "tasks_resolved": 0,
            "apply_rate": 0.0,
            "resolve_rate": 0.0,
            "f2p_pass_rate": 0.0,
            "p2p_regression_rate": 0.0,
        }

    applied = sum(
        1 for result in task_results
        if result.get("patch_applied")
    )

    resolved = sum(
        1 for result in task_results
        if result.get("resolved")
    )

    total_f2p = sum(
        result.get("f2p_total", 0) for result in task_results
    )

    passed_f2p = sum(
        result.get("f2p_passed", 0) for result in task_results
    )

    total_p2p = sum(
        result.get("p2p_total", 0) for result in task_results
    )

    failed_p2p = sum(
        result.get("p2p_failed", 0) for result in task_results
    )

    return {
        "total_tasks": total,
        "patches_applied": applied,
        "tasks_resolved": resolved,
        "apply_rate": round(applied / total, 4),
        "resolve_rate": round(resolved / total, 4),
        "f2p_pass_rate": (
            round(passed_f2p / total_f2p, 4)
            if total_f2p else 0.0
        ),
        "p2p_regression_rate": (
            round(failed_p2p / total_p2p, 4)
            if total_p2p else 0.0
        ),
    }


def save_evaluation_run(
    run_id: str,
    config_info: dict,
    task_results: list[dict],
    output_root: str = "evaluation/results",
) -> Path:
    """
    Save a reproducible evaluation run.

    Creates:
    - summary.json: run metadata and calculated metrics
    - metrics.csv: individual task results
    """
    run_dir = Path(output_root) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    metrics = compute_run_metrics(task_results)

    manifest = {
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": get_git_commit_sha(),
        "config": config_info,
        "metrics": metrics,
    }

    summary_file = run_dir / "summary.json"

    summary_file.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    metrics_file = run_dir / "metrics.csv"

    pd.DataFrame(task_results).to_csv(
        metrics_file,
        index=False,
        encoding="utf-8",
    )

    return run_dir
