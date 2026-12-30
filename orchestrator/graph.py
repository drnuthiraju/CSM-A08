import argparse
import csv
import json
import os
from typing import Callable, Dict, Optional

from langgraph.graph import END, START, StateGraph

from orchestrator.state import ActionLogEntry, OrchestratorState, WorkflowStatus


def _log_entry(state: OrchestratorState, node: str, transition: str, detail: str) -> list:
    return [
        ActionLogEntry(
            step=state.step_count + 1,
            node=node,
            transition=transition,
            detail=detail,
        )
    ]


def build_orchestrator_graph(scenario: str = "retry_then_pass"):
    """
    Build the M3 LangGraph state machine:
      START -> analyse -> locate -> plan -> generate -> test -> review -> (pr_gate | generate | halt_fail) -> END

    `scenario` controls deterministic demo/test verification modes:
      - 'pass_first': passes test & QA on attempt 0
      - 'retry_then_pass': fails test on attempt 0, repairs cleanly on retry 1
      - 'fail_cap': fails tests repeatedly until retry_count == max_retries (halts cleanly)
      - 'budget_stop': exceeds budget_usd before retry (halts cleanly)
    """

    def analyse_node(state: OrchestratorState) -> Dict:
        summary = f"Analysed {state.instance_id} ({len(state.issue_text.split())} issue words)"
        return {
            "analysis_summary": summary,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(state, "analyse", "analyse->locate", summary),
        }

    def locate_node(state: OrchestratorState) -> Dict:
        if scenario == "locate_empty":
            return {
                "retrieved_files": [],
                "status": WorkflowStatus.FAILED_LOCATE_EMPTY,
                "step_count": state.step_count + 1,
                "action_log": _log_entry(state, "locate", "locate->halt_fail", "No candidate files retrieved"),
            }
        files = [f"{state.repo_name.split('/')[-1]}/target_module.py"]
        return {
            "retrieved_files": files,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(state, "locate", "locate->plan", f"Retrieved {files}"),
        }

    def plan_node(state: OrchestratorState) -> Dict:
        steps = [
            f"Inspect {state.retrieved_files[0]}",
            "Implement minimal targeted diff",
            "Verify pytest suite in Docker sandbox",
        ]
        return {
            "plan_steps": steps,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(state, "plan", "plan->generate", f"Planned {len(steps)} steps"),
        }

    def generate_node(state: OrchestratorState) -> Dict:
        attempt = state.retry_count
        added_cost = 0.02 if scenario != "budget_stop" else 1.50
        new_cost = round(state.cost_usd + added_cost, 4)
        feedback_tag = "with stderr fix" if state.test_stderr else "initial patch"
        patch = f"--- a/{state.retrieved_files[0]}\n+++ b/{state.retrieved_files[0]}\n# attempt={attempt} ({feedback_tag})"
        return {
            "candidate_patch": patch,
            "cost_usd": new_cost,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(
                state, "generate", "generate->test", f"Generated diff attempt={attempt} ({feedback_tag}), cost=${new_cost}"
            ),
        }

    def test_node(state: OrchestratorState) -> Dict:
        if scenario == "pass_first":
            passed, err = True, ""
        elif scenario == "retry_then_pass":
            passed = state.retry_count >= 1
            err = "" if passed else "AssertionError: FileUploadPermissionsTest failed (0o600 expected)"
        else:
            passed, err = False, f"AssertionError persisted on attempt {state.retry_count}"
        return {
            "tests_passed": passed,
            "test_stderr": err,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(
                state, "test", "test->review", "Docker pytest PASS" if passed else f"Docker pytest FAIL: {err}"
            ),
        }

    def review_node(state: OrchestratorState) -> Dict:
        if state.tests_passed:
            return {
                "qa_approved": True,
                "qa_feedback": "Diff localized, tests pass inside isolated container.",
                "step_count": state.step_count + 1,
                "action_log": _log_entry(state, "review", "review->route", "QA approved"),
            }
        if state.retry_count >= state.max_retries:
            return {
                "qa_approved": False,
                "status": WorkflowStatus.FAILED_MAX_RETRIES,
                "qa_feedback": f"Retry budget exhausted ({state.retry_count}/{state.max_retries}): {state.test_stderr}",
                "step_count": state.step_count + 1,
                "action_log": _log_entry(
                    state, "review", "review->route", f"Retry budget exhausted ({state.retry_count}/{state.max_retries})"
                ),
            }
        next_retry = state.retry_count + 1
        return {
            "qa_approved": False,
            "qa_feedback": f"Retry {next_retry}/{state.max_retries}: address {state.test_stderr}",
            "retry_count": next_retry,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(
                state, "review", "review->route", f"QA requested retry={next_retry}/{state.max_retries}"
            ),
        }

    def pr_gate_node(state: OrchestratorState) -> Dict:
        payload = {
            "title": f"Fix {state.instance_id}",
            "files": state.retrieved_files,
            "patch_preview": state.candidate_patch,
            "auto_merge": False,
        }
        return {
            "status": WorkflowStatus.AWAITING_HUMAN_PR_APPROVAL,
            "pr_payload": payload,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(state, "pr_gate", "pr_gate->END", "Prepared PR for human approval (auto_merge=False)"),
        }

    def halt_fail_node(state: OrchestratorState) -> Dict:
        if state.status == WorkflowStatus.FAILED_LOCATE_EMPTY:
            term_status = WorkflowStatus.FAILED_LOCATE_EMPTY
        elif state.cost_usd > state.budget_usd:
            term_status = WorkflowStatus.FAILED_BUDGET_EXCEEDED
        else:
            term_status = WorkflowStatus.FAILED_MAX_RETRIES
        return {
            "status": term_status,
            "step_count": state.step_count + 1,
            "action_log": _log_entry(state, "halt_fail", "halt_fail->END", f"Stopped safely: {term_status.value}"),
        }

    def route_after_locate(state: OrchestratorState) -> str:
        return "halt_fail" if not state.retrieved_files else "plan"

    def route_after_review(state: OrchestratorState) -> str:
        if state.tests_passed and state.qa_approved:
            return "pr_gate"
        if state.cost_usd > state.budget_usd or state.status != WorkflowStatus.RUNNING:
            return "halt_fail"
        return "generate"

    builder = StateGraph(OrchestratorState)
    builder.add_node("analyse", analyse_node)
    builder.add_node("locate", locate_node)
    builder.add_node("plan", plan_node)
    builder.add_node("generate", generate_node)
    builder.add_node("test", test_node)
    builder.add_node("review", review_node)
    builder.add_node("pr_gate", pr_gate_node)
    builder.add_node("halt_fail", halt_fail_node)

    builder.add_edge(START, "analyse")
    builder.add_edge("analyse", "locate")
    builder.add_conditional_edges("locate", route_after_locate, {"plan": "plan", "halt_fail": "halt_fail"})
    builder.add_edge("plan", "generate")
    builder.add_edge("generate", "test")
    builder.add_edge("test", "review")
    builder.add_conditional_edges(
        "review",
        route_after_review,
        {"pr_gate": "pr_gate", "generate": "generate", "halt_fail": "halt_fail"},
    )
    builder.add_edge("pr_gate", END)
    builder.add_edge("halt_fail", END)
    return builder.compile()


def load_sample_task(instance_id: str) -> tuple[str, str]:
    manifest = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "expermiments", "experiments", "M1", "dataset", "evaluation_only", "selection_manifest.csv",
    )
    if os.path.exists(manifest):
        with open(manifest, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["instance_id"] == instance_id:
                    return row["repo"], f"Issue {instance_id} ({row['issue_words']} words, fail_tests={row['fail_test_count']})"
    return "django/django", f"Sample issue description for {instance_id}"


def run_sample_workflow(instance_id: str, scenario: str = "retry_then_pass", max_retries: int = 3) -> OrchestratorState:
    repo_name, issue_text = load_sample_task(instance_id)
    app = build_orchestrator_graph(scenario=scenario)
    init_state = OrchestratorState(
        instance_id=instance_id,
        repo_name=repo_name,
        issue_text=issue_text,
        max_retries=max_retries,
    )
    final_dict = app.invoke(init_state)
    return OrchestratorState(**final_dict)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run M3 LangGraph Orchestrator skeleton demo")
    parser.add_argument("--sample", default="django__django-10914", help="Pilot SWE-bench instance_id")
    parser.add_argument("--simulate", default="retry_then_pass", choices=["pass_first", "retry_then_pass", "fail_cap", "budget_stop", "locate_empty"])
    parser.add_argument("--max_retries", type=int, default=3)
    args = parser.parse_args()

    result = run_sample_workflow(args.sample, scenario=args.simulate, max_retries=args.max_retries)
    print(json.dumps(result.model_dump(), indent=2, default=str))
