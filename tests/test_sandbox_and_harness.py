import json
from sandbox.docker_sandbox import DockerSandbox
from evaluation.swebench_harness import export_predictions_to_jsonl


def test_docker_sandbox_security_flags(tmp_path):
    sb = DockerSandbox(str(tmp_path), memory_limit="1g", cpu_limit="0.5")
    cmd = sb.build_docker_command("pytest -q")
    assert "--network" in cmd and "none" in cmd
    assert "--cap-drop" in cmd and "ALL" in cmd
    assert "no-new-privileges" in cmd
    assert f"{tmp_path.resolve()}:/workspace:rw" in cmd


def test_export_predictions_to_jsonl(tmp_path):
    out = tmp_path / "preds.jsonl"
    export_predictions_to_jsonl(
        [{"instance_id": "django__django-10914", "model_patch": "diff"}], out
    )
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["instance_id"] == "django__django-10914" and row["model_patch"] == "diff"