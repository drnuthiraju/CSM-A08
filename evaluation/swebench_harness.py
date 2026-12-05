import argparse
import json
import subprocess
import sys
from pathlib import Path

GOLD_PATH = Path("expermiments/experiments/M1/dataset/evaluation_only/gold_references.json")


def export_predictions_to_jsonl(predictions: list[dict], out_jsonl: Path,
                                default_model: str = "magis-csm-a08") -> Path:
    """Convert MAGIS result dicts into SWE-bench JSONL prediction records."""
    out_jsonl = Path(out_jsonl)
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with out_jsonl.open("w", encoding="utf-8") as f:
        for rec in predictions:
            row = {
                "instance_id": rec["instance_id"],
                "model_name_or_path": str(rec.get("model_name_or_path", default_model)),
                "model_patch": rec.get("model_patch") or "",
            }
            f.write(json.dumps(row) + "\n")
    return out_jsonl


def export_gold_as_predictions(
    gold_path: Path = GOLD_PATH,
    out_jsonl: Path = Path("evaluation/results/gold_predictions.jsonl"),
) -> Path:
    """Create a gold-patch JSONL file to sanity-check the Docker harness."""
    gold_records = json.loads(gold_path.read_text(encoding="utf-8"))
    preds = [
        {"instance_id": r["instance_id"], "model_name_or_path": "gold", "model_patch": r["patch"]}
        for r in gold_records
    ]
    return export_predictions_to_jsonl(preds, out_jsonl, default_model="gold")


def run_swebench_docker_eval(
    predictions_jsonl: Path,
    run_id: str,
    dataset_name: str = "princeton-nlp/SWE-bench_Lite",
    max_workers: int = 2,
    instance_ids: list[str] | None = None,
) -> int:
    """Invoke official swebench.harness.run_evaluation in Docker."""
    cmd = [
        sys.executable, "-m", "swebench.harness.run_evaluation",
        "--dataset_name", dataset_name,
        "--predictions_path", str(predictions_jsonl),
        "--max_workers", str(max_workers),
        "--run_id", run_id,
    ]
    if instance_ids:
        cmd.extend(["--instance_ids", *instance_ids])
    return subprocess.run(cmd, check=False).returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check_gold", action="store_true")
    parser.add_argument("--run_gold_docker", action="store_true")
    parser.add_argument("--run_id", default="m1_gold_validation")
    args = parser.parse_args()

    if args.check_gold or args.run_gold_docker:
        jsonl_path = export_gold_as_predictions()
        print(f"Exported gold predictions to {jsonl_path}")
        if args.run_gold_docker:
            gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
            ids = [r["instance_id"] for r in gold]
            raise SystemExit(run_swebench_docker_eval(jsonl_path, args.run_id, instance_ids=ids))