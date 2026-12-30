"""M3.4 Structured Action-Log Exporter & Audit Summarizer."""
import json
from pathlib import Path


def write_action_trace(instance_id: str, action_log: list, status: str,
                       out_dir: Path = Path("evaluation/results/traces")) -> Path:
    """Persist append-only M3 action log entries as JSONL for offline audit."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    trace_file = out_dir / f"{instance_id}.jsonl"
    with trace_file.open("w", encoding="utf-8") as fh:
        for entry in action_log:
            row = entry.model_dump() if hasattr(entry, "model_dump") else dict(entry)
            row["terminal_status"] = str(getattr(status, "value", status))
            fh.write(json.dumps(row) + "\n")
    return trace_file


def load_action_trace(trace_file: Path) -> list[dict]:
    lines = Path(trace_file).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]