
"""
M1.3 - Retrieval Evaluation for MAGIS

Evaluates how accurately the retrieval system identifies source-code
files associated with SWE-bench GitHub issues.

Metrics:
    - Hit@K
    - Recall@K
    - Precision@K
    - Mean Reciprocal Rank (MRR)
"""

import argparse
import json
import re
from pathlib import Path

import pandas as pd


# Dataset paths used by the MAGIS M1 benchmark.
DEFAULT_AGENT_CSV = Path(
    "expermiments/experiments/M1/dataset/agent_input/selected_tasks.csv"
)
DEFAULT_MANIFEST = Path(
    "expermiments/experiments/M1/dataset/evaluation_only/selection_manifest.csv"
)
DEFAULT_GOLD = Path(
    "expermiments/experiments/M1/dataset/evaluation_only/gold_references.json"
)


def normalize_file_path(file_path: str) -> str:
    """Normalize file paths for consistent comparison."""
    return str(file_path).strip().replace("\\", "/").removeprefix("./")


def extract_gold_files_from_patch(patch_text: str) -> list[str]:
    """
    Extract actual modified file paths from a unified Git diff patch.

    The gold patch is used only for evaluation. It must never be
    provided as input to the retrieval agent.
    """
    files = []

    for line in (patch_text or "").splitlines():
        if line.startswith("diff --git "):
            parts = line.split()
            if len(parts) >= 4:
                file_path = parts[3].removeprefix("b/")
                files.append(normalize_file_path(file_path))

    return sorted(set(files))


def load_gold_file_map(
    manifest_csv: Path = DEFAULT_MANIFEST,
    gold_json: Path = DEFAULT_GOLD,
) -> dict[str, list[str]]:
    """
    Load the mapping of issue IDs to their actual modified files.

    Gold patches are preferred when available. The selection manifest
    is used as a fallback.
    """
    if gold_json.exists():
        records = json.loads(gold_json.read_text(encoding="utf-8"))

        if not isinstance(records, list):
            raise ValueError("Gold references must contain a JSON list.")

        mapping = {}

        for record in records:
            instance_id = record.get("instance_id")
            patch = record.get("patch", "")

            if not instance_id:
                raise ValueError("A gold reference is missing instance_id.")

            mapping[instance_id] = extract_gold_files_from_patch(patch)

        return mapping

    if not manifest_csv.exists():
        raise FileNotFoundError(
            f"Neither gold references nor manifest were found: "
            f"{gold_json}, {manifest_csv}"
        )

    df = pd.read_csv(manifest_csv)

    required_columns = {"instance_id", "modified_files"}
    if not required_columns.issubset(df.columns):
        raise ValueError(
            f"Manifest must contain columns: {required_columns}"
        )

    mapping = {}

    for _, row in df.iterrows():
        instance_id = str(row["instance_id"])
        raw_files = row["modified_files"]

        if pd.isna(raw_files):
            files = []
        else:
            files = [
                normalize_file_path(path)
                for path in str(raw_files).split(",")
                if path.strip()
            ]

        mapping[instance_id] = files

    return mapping


def score_retrieval_instance(
    predicted: list[str],
    gold: list[str],
    k: int = 5,
) -> dict:
    """
    Calculate retrieval metrics for one issue.

    Hit@K: 1 if at least one gold file appears in top K.
    Recall@K: Relevant retrieved files / all gold files.
    Precision@K: Relevant retrieved files / retrieved top K files.
    Reciprocal Rank: 1 / rank of the first correct prediction.
    """
    if k <= 0:
        raise ValueError("k must be a positive integer.")

    # Normalize and remove duplicate predictions while preserving rank.
    predictions = list(
        dict.fromkeys(normalize_file_path(f) for f in predicted if f)
    )
    gold_set = {
        normalize_file_path(f) for f in gold if f
    }

    top_k = predictions[:k]
    hits = [file_path for file_path in top_k if file_path in gold_set]

    hit_at_k = 1.0 if hits else 0.0
    recall_at_k = len(hits) / len(gold_set) if gold_set else 0.0
    precision_at_k = len(hits) / len(top_k) if top_k else 0.0

    reciprocal_rank = 0.0

    for rank, file_path in enumerate(top_k, start=1):
        if file_path in gold_set:
            reciprocal_rank = 1.0 / rank
            break

    return {
        "hit": hit_at_k,
        "recall": recall_at_k,
        "precision": precision_at_k,
        "rr": reciprocal_rank,
    }


def evaluate_retrieval(
    predictions: dict[str, list[str]],
    gold_map: dict[str, list[str]],
    k: int = 5,
) -> dict:
    """Aggregate retrieval metrics across all benchmark tasks."""
    if k <= 0:
        raise ValueError("k must be a positive integer.")

    per_task = {}

    for instance_id, gold_files in gold_map.items():
        predicted_files = predictions.get(instance_id, [])

        per_task[instance_id] = score_retrieval_instance(
            predicted_files,
            gold_files,
            k=k,
        )

    num_tasks = len(per_task)

    if num_tasks == 0:
        raise ValueError("No benchmark tasks were available for evaluation.")

    return {
        "k": k,
        "num_tasks": num_tasks,
        f"hit@{k}": round(
            sum(result["hit"] for result in per_task.values()) / num_tasks,
            4,
        ),
        f"recall@{k}": round(
            sum(result["recall"] for result in per_task.values()) / num_tasks,
            4,
        ),
        f"precision@{k}": round(
            sum(result["precision"] for result in per_task.values()) / num_tasks,
            4,
        ),
        "mrr": round(
            sum(result["rr"] for result in per_task.values()) / num_tasks,
            4,
        ),
        "per_task": per_task,
    }


def _extract_file_mentions(problem_statement: str) -> list[str]:
    """
    Baseline heuristic that extracts Python file paths explicitly
    mentioned in a GitHub issue description.

    This is a simple baseline, not a semantic code retrieval engine.
    """
    pattern = r"(?<![A-Za-z0-9_./-])(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.py\b"

    matches = re.findall(pattern, problem_statement or "")

    return list(
        dict.fromkeys(normalize_file_path(path) for path in matches)
    )


def main():
    """Run retrieval evaluation and save a JSON report."""
    parser = argparse.ArgumentParser(
        description="M1.3 MAGIS Retrieval Evaluation"
    )

    parser.add_argument(
        "--top_k",
        type=int,
        default=5,
        help="Number of top retrieved files to evaluate.",
    )

    parser.add_argument(
        "--pred_json",
        type=str,
        default=None,
        help="Optional JSON file containing retrieval predictions.",
    )

    args = parser.parse_args()

    if args.top_k <= 0:
        parser.error("--top_k must be a positive integer.")

    # Load actual modified files from the evaluation-only references.
    gold_map = load_gold_file_map()

    if args.pred_json:
        prediction_path = Path(args.pred_json)

        if not prediction_path.exists():
            parser.error(f"Prediction file does not exist: {prediction_path}")

        predictions = json.loads(
            prediction_path.read_text(encoding="utf-8")
        )

        if not isinstance(predictions, dict):
            parser.error("Prediction JSON must contain an object.")

    else:
        # Run the simple filename-mention baseline on agent-visible data.
        if not DEFAULT_AGENT_CSV.exists():
            parser.error(f"Agent input CSV not found: {DEFAULT_AGENT_CSV}")

        df = pd.read_csv(DEFAULT_AGENT_CSV)

        required_columns = {"instance_id", "problem_statement"}
        if not required_columns.issubset(df.columns):
            parser.error(
                f"Agent CSV must contain columns: {required_columns}"
            )

        predictions = {
            row["instance_id"]: _extract_file_mentions(
                row["problem_statement"]
            )
            for _, row in df.iterrows()
        }

    report = evaluate_retrieval(
        predictions,
        gold_map,
        k=args.top_k,
    )

    output_dir = Path("evaluation/results")
    output_dir.mkdir(parents=True, exist_ok=True)

    output_file = output_dir / "retrieval_report.json"

    output_file.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    summary = {
        key: value
        for key, value in report.items()
        if key != "per_task"
    }

    print(json.dumps(summary, indent=2))
    print(f"\nDetailed report saved to: {output_file}")


if __name__ == "__main__":
    main()
