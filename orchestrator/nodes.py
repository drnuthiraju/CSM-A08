"""M3.2 Agent Role Handlers sharing the OrchestratorState blackboard."""
import re

from orchestrator.state import ActionLogEntry, OrchestratorState


def _extract_py_mentions(text: str) -> list[str]:
    pattern = r"(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.py\b"
    return list(dict.fromkeys(re.findall(pattern, text or "")))


class AnalystRole:
    """Extracts problem intent and initial module clues from issue_text."""

    def run(self, state: OrchestratorState) -> dict:
        words = len((state.issue_text or "").split())
        summary = f"Analysed {state.instance_id} ({words} words in issue description)"
        return {
            "analysis_summary": summary,
            "step_count": state.step_count + 1,
            "action_log": [ActionLogEntry(step=state.step_count + 1, node="analyse",
                                          transition="analyse->locate", detail=summary)],
        }


class LocatorRole:
    """Proposes candidate repository files without reading any gold patches."""

    def run(self, state: OrchestratorState) -> dict:
        files = _extract_py_mentions(state.issue_text)
        if not files:
            pkg = state.repo_name.split("/")[-1]
            files = [f"{pkg}/__init__.py"]
        return {
            "retrieved_files": files[:5],
            "step_count": state.step_count + 1,
            "action_log": [ActionLogEntry(step=state.step_count + 1, node="locate",
                                          transition="locate->plan", detail=f"Found {files[:5]}")],
        }


class PlannerRole:
    """Builds an ordered verification plan over retrieved files."""

    def run(self, state: OrchestratorState) -> dict:
        target = state.retrieved_files[0] if state.retrieved_files else "target_module.py"
        steps = [f"Inspect {target}", "Generate minimal unified diff", "Run pytest in DockerSandbox"]
        return {
            "plan_steps": steps,
            "step_count": state.step_count + 1,
            "action_log": [ActionLogEntry(step=state.step_count + 1, node="plan",
                                          transition="plan->generate", detail=f"{len(steps)} steps")],
        }