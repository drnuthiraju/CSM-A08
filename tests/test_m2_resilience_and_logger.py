import sys
import types

import pytest

sys.modules.setdefault(
    "litellm",
    types.SimpleNamespace(completion=lambda **k: {}, completion_cost=lambda **k: 0.0),
)

from llm.resilience import BudgetExceededError, ResilientLLMCaller, RetryConfig
from orchestrator.action_logger import load_action_trace, write_action_trace


def test_resilient_caller_recovers_from_429_and_enforces_budget():
    attempts = {"n": 0}
    sleeps = []

    def flaky_complete(model_name, messages):
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise RuntimeError("HTTP 429 rate limit exceeded")
        return {"choices": [{"message": {"content": "ok"}}]}

    cfg = RetryConfig(max_attempts=3, base_delay_sec=0.1, max_budget_usd=0.02)
    caller = ResilientLLMCaller(flaky_complete, cfg, sleep_fn=sleeps.append)
    out = caller.call_with_retry("nvidia/nemotron-3", [{"role": "user", "content": "hi"}], 0.02)
    assert out["choices"][0]["message"]["content"] == "ok"
    assert sleeps == [0.1]
    with pytest.raises(BudgetExceededError):
        caller.call_with_retry("nvidia/nemotron-3", [{"role": "user", "content": "hi"}])


def test_action_logger_roundtrip(tmp_path):
    entries = [
        {"step": 1, "node": "analyse", "transition": "analyse->locate", "detail": "ok"},
        {"step": 2, "node": "locate", "transition": "locate->plan", "detail": "1 file"},
    ]
    path = write_action_trace("django__django-10914", entries,
                              "awaiting_human_pr_approval", out_dir=tmp_path)
    loaded = load_action_trace(path)
    assert len(loaded) == 2
    assert loaded[1]["terminal_status"] == "awaiting_human_pr_approval"