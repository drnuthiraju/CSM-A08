from orchestrator.state import OrchestratorState
from orchestrator.nodes import AnalystRole, LocatorRole, PlannerRole
from sandbox.patch_runner import SandboxPatchRunner


def test_role_sequence_updates_blackboard():
    state = OrchestratorState(
        instance_id="django__django-10914",
        repo_name="django/django",
        issue_text="Check storage issue in django/core/files/storage.py",
    )
    up1 = AnalystRole().run(state)
    state = state.model_copy(update=up1)
    up2 = LocatorRole().run(state)
    state = state.model_copy(update=up2)
    up3 = PlannerRole().run(state)

    assert "django/core/files/storage.py" in state.retrieved_files
    assert len(up3["plan_steps"]) == 3


def test_sandbox_patch_runner_blocks_bad_diff_and_isolates_network(tmp_path):
    runner = SandboxPatchRunner(repo_path=str(tmp_path))
    bad = runner.verify_patch("not a diff", dry_run=True)
    assert bad.patch_valid is False and bad.passed is False

    ok = runner.verify_patch("--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b", dry_run=True)
    assert ok.patch_valid is True and ok.passed is True
    assert "--network" in ok.docker_command and "none" in ok.docker_command