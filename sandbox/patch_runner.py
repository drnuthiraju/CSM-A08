"""M2/M3 Sandbox Bridge: validates patches safely inside DockerSandbox."""
from dataclasses import dataclass

from sandbox.docker_sandbox import DockerSandbox


@dataclass
class PatchTestOutcome:
    patch_valid: bool
    passed: bool
    returncode: int
    stderr_tail: str
    docker_command: list[str]


def is_valid_unified_diff(patch_text: str) -> bool:
    """Reject empty or malformed diffs before spending container time."""
    text = (patch_text or "").strip()
    return ("--- " in text and "+++ " in text) or ("diff --git " in text)


class SandboxPatchRunner:
    """Executes test suites inside network-isolated DockerSandbox."""

    def __init__(self, repo_path: str, timeout_seconds: int = 120):
        self.sandbox = DockerSandbox(repo_path=repo_path, timeout_seconds=timeout_seconds)

    def preview_command(self, test_cmd: str = "pytest -q") -> list[str]:
        return self.sandbox.build_docker_command(test_cmd)

    def verify_patch(self, patch_text: str, test_cmd: str = "pytest -q",
                     dry_run: bool = False) -> PatchTestOutcome:
        cmd = self.preview_command(test_cmd)
        if not is_valid_unified_diff(patch_text):
            return PatchTestOutcome(False, False, 2, "Invalid or empty unified diff", cmd)
        if dry_run:
            return PatchTestOutcome(True, True, 0, "", cmd)
        res = self.sandbox.run_tests(test_cmd=test_cmd)
        return PatchTestOutcome(
            patch_valid=True,
            passed=(res.returncode == 0),
            returncode=res.returncode,
            stderr_tail=(res.stderr or "")[-500:],
            docker_command=cmd,
        )