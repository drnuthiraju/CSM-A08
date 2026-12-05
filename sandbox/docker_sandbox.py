import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SandboxResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    command: list[str] | None = None


class DockerSandbox:
    """Isolated Docker execution sandbox for target repositories (no host access)."""

    def __init__(
        self,
        repo_path: str,
        image: str = "python:3.11-slim",
        memory_limit: str = "2g",
        cpu_limit: str = "1.0",
        timeout_seconds: int = 120,
    ):
        self.repo_path = str(Path(repo_path).resolve())
        self.image = image
        self.memory_limit = memory_limit
        self.cpu_limit = cpu_limit
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def is_docker_available() -> bool:
        try:
            res = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=10)
            return res.returncode == 0
        except Exception:
            return False

    def build_docker_command(self, cmd: str | list[str]) -> list[str]:
        shell_cmd = cmd if isinstance(cmd, str) else " ".join(cmd)
        return [
            "docker", "run", "--rm",
            "--network", "none",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", self.memory_limit,
            "--cpus", self.cpu_limit,
            "--pids-limit", "128",
            "-v", f"{self.repo_path}:/workspace:rw",
            "-w", "/workspace",
            self.image,
            "sh", "-c", shell_cmd,
        ]

    def run_command(self, cmd: str | list[str], timeout: int | None = None) -> SandboxResult:
        docker_cmd = self.build_docker_command(cmd)
        effective_timeout = timeout or self.timeout_seconds
        try:
            proc = subprocess.run(
                docker_cmd, capture_output=True, text=True, timeout=effective_timeout
            )
            return SandboxResult(proc.returncode, proc.stdout, proc.stderr, False, docker_cmd)
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout or ""
            if isinstance(out, bytes):
                out = out.decode("utf-8", errors="replace")
            return SandboxResult(
                returncode=124,
                stdout=out,
                stderr=f"Sandbox timeout after {effective_timeout}s",
                timed_out=True,
                command=docker_cmd,
            )

    def run_tests(self, test_cmd: str = "pytest -q") -> SandboxResult:
        return self.run_command(test_cmd)