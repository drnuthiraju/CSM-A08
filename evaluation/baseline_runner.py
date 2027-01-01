"""M1 Final Closure: Reproducible 15-Task Retrieval & Harness Baseline Runner."""

import json
from pathlib import Path

import pandas as pd

from evaluation.metrics import (
    get_git_commit_sha,
    save_evaluation_run,
    set_reproducible_seed,
)
from evaluation.retrieval_eval import (
    DEFAULT_AGENT_CSV,
    DEFAULT_GOLD,
    DEFAULT_MANIFEST,
    _extract_file_mentions,
    evaluate_retrieval,
    load_gold_file_map,
)
from evaluation.swebench_harness import export_gold_as_predictions

# Evaluation-only columns that must never reach the agent input.
FORBIDDEN_COLUMNS = {"patch", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS"}


def run_m1_week3_baseline(
    agent_csv: Path = DEFAULT_AGENT_CSV,
    manifest_csv: Path = DEFAULT_MANIFEST,
    gold_json: Path = DEFAULT_GOLD,
    top_k: int = 5,
    seed: int = 42,
    output_root: str = "evaluation/results",
) -> dict:
    """Evaluate the filename-mention baseline on agent-visible data only.

    Gold patches are read only after predictions are made, for scoring.
    """
    set_reproducible_seed(seed)

    df = pd.read_csv(agent_csv)
    leaked = FORBIDDEN_COLUMNS & set(df.columns)
    if leaked:
        raise ValueError(
            f"Leakage detected: agent CSV contains {sorted(leaked)}."
        )

    predictions = {
        str(row["instance_id"]): _extract_file_mentions(
            str(row.get("problem_statement", ""))
        )
        for _, row in df.iterrows()
    }

    gold_map = load_gold_file_map(manifest_csv=manifest_csv, gold_json=gold_json)
    retrieval_summary = evaluate_retrieval(
        predictions=predictions, gold_map=gold_map, k=top_k
    )

    gold_jsonl = export_gold_as_predictions(
        gold_path=gold_json,
        out_jsonl=Path(output_root) / "gold_predictions.jsonl",
    )

    # This baseline only retrieves files. It generates no patch and runs no
    # tests, so the patch and test fields stay at False / 0.
    task_results = [
        {
            "instance_id": iid,
            "patch_applied": False,
            "resolved": False,
            "f2p_total": 0,
            "f2p_passed": 0,
            "p2p_total": 0,
            "p2p_failed": 0,
            "files_predicted": len(predictions.get(iid, [])),
            "hit_at_k": retrieval_summary["per_task"][iid]["hit"],
            "recall_at_k": retrieval_summary["per_task"][iid]["recall"],
        }
        for iid in gold_map
    ]

    run_dir = save_evaluation_run(
        run_id="m1_week3_baseline",
        config_info={
            "seed": seed,
            "top_k": top_k,
            "git_sha": get_git_commit_sha(),
        },
        task_results=task_results,
        output_root=output_root,
    )

    # summary.json only holds patch metrics, so save retrieval scores beside it.
    (run_dir / "retrieval_summary.json").write_text(
        json.dumps(retrieval_summary, indent=2), encoding="utf-8"
    )

    return {
        "num_tasks": retrieval_summary["num_tasks"],
        f"hit@{top_k}": retrieval_summary[f"hit@{top_k}"],
        f"recall@{top_k}": retrieval_summary[f"recall@{top_k}"],
        "mrr": retrieval_summary["mrr"],
        "gold_jsonl": str(gold_jsonl),
        "run_dir": str(run_dir),
    }


if __name__ == "__main__":
    print(run_m1_week3_baseline())
