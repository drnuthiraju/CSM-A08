from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, List, Optional
import operator

from pydantic import BaseModel, Field, model_validator


class WorkflowStatus(str, Enum):
    RUNNING = "running"
    AWAITING_HUMAN_PR_APPROVAL = "awaiting_human_pr_approval"
    FAILED_MAX_RETRIES = "failed_max_retries"
    FAILED_BUDGET_EXCEEDED = "failed_budget_exceeded"
    FAILED_LOCATE_EMPTY = "failed_locate_empty"


class ActionLogEntry(BaseModel):
    step: int = Field(ge=1)
    node: str
    transition: str
    detail: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class OrchestratorState(BaseModel):
    """Shared Pydantic blackboard passed between LangGraph M3 nodes."""

    # Input specification
    instance_id: str
    repo_name: str
    issue_text: str

    # Stage outputs along analyse -> locate -> plan -> generate -> test -> review -> pr
    analysis_summary: str = ""
    retrieved_files: List[str] = Field(default_factory=list)
    plan_steps: List[str] = Field(default_factory=list)
    candidate_patch: str = ""

    # Verification & review state
    tests_passed: bool = False
    test_stderr: str = ""
    qa_approved: bool = False
    qa_feedback: str = ""

    # Bounded retry, budget, and safety guards
    retry_count: int = Field(default=0, ge=0)
    max_retries: int = Field(default=3, ge=0, le=10)
    cost_usd: float = Field(default=0.0, ge=0.0)
    budget_usd: float = Field(default=1.0, gt=0.0)
    human_approved: bool = False  # Never auto-merge (M6 oversight gate)

    # Monotonic trace & terminal outcome
    step_count: int = Field(default=0, ge=0)
    status: WorkflowStatus = WorkflowStatus.RUNNING
    pr_payload: Optional[dict] = None
    action_log: Annotated[List[ActionLogEntry], operator.add] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def check_invariants(self) -> "OrchestratorState":
        if self.retry_count > self.max_retries:
            raise ValueError("retry_count cannot exceed max_retries")
        if self.human_approved and self.pr_payload is None:
            raise ValueError("human_approved requires a generated pr_payload")
        return self
