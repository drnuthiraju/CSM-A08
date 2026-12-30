from orchestrator.graph import run_sample_workflow
from orchestrator.state import WorkflowStatus


def test_m3_retry_then_pass_invariants():
    final = run_sample_workflow("django__django-10914", scenario="retry_then_pass", max_retries=3)
    assert final.status == WorkflowStatus.AWAITING_HUMAN_PR_APPROVAL
    assert final.tests_passed is True
    assert final.qa_approved is True
    assert final.human_approved is False  # Never auto-merge
    assert final.retry_count == 1
    assert final.step_count == len(final.action_log)
    assert final.step_count <= 4 + 3 * (final.max_retries + 1)


def test_m3_fail_cap_bounded_termination():
    final = run_sample_workflow("sympy__sympy-16106", scenario="fail_cap", max_retries=3)
    assert final.status == WorkflowStatus.FAILED_MAX_RETRIES
    assert final.tests_passed is False
    assert final.pr_payload is None
    assert final.retry_count == 3  # Bounded invariant: 0 <= retry_count <= max_retries (1 initial + 3 retries = 4 failures)
    assert final.step_count == len(final.action_log)
    assert final.step_count == 4 + 3 * (final.max_retries + 1)


def test_m3_budget_stop_rule():
    final = run_sample_workflow("django__django-10914", scenario="budget_stop", max_retries=3)
    assert final.status == WorkflowStatus.FAILED_BUDGET_EXCEEDED
    assert final.cost_usd > final.budget_usd
    assert final.step_count == len(final.action_log)
