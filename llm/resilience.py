"""M2 Resilience Wrapper: rate-limit retry backoff, Nemotron 3 preset & budget guard."""
import time
from dataclasses import dataclass
from typing import Callable

NEMOTRON_PRESET = {
    "provider": "nvidia_nim",
    "model_id": "nvidia_nim/nvidia/llama-3.1-nemotron-70b-instruct",
    "api_base_env": "NVIDIA_NIM_API_BASE",
}


@dataclass
class RetryConfig:
    max_attempts: int = 3
    base_delay_sec: float = 0.05
    max_budget_usd: float = 1.0


class BudgetExceededError(RuntimeError):
    """Raised before making an LLM call once cumulative USD budget is exhausted."""


def is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "rate limit" in msg or "too many requests" in msg


class ResilientLLMCaller:
    """Wraps any provider.complete(...) callable with retry backoff & cost guard."""

    def __init__(self, complete_fn: Callable[..., dict], config: RetryConfig | None = None,
                 sleep_fn: Callable[[float], None] = time.sleep):
        self.complete_fn = complete_fn
        self.config = config or RetryConfig()
        self.sleep_fn = sleep_fn
        self.spent_usd = 0.0

    def call_with_retry(self, model_name: str, messages: list[dict],
                        estimated_cost_usd: float = 0.02) -> dict:
        if self.spent_usd >= self.config.max_budget_usd:
            raise BudgetExceededError(
                f"Spent ${self.spent_usd:.4f} >= ${self.config.max_budget_usd:.4f}")
        last_exc = None
        for attempt in range(self.config.max_attempts):
            try:
                resp = self.complete_fn(model_name=model_name, messages=messages)
                self.spent_usd = round(self.spent_usd + estimated_cost_usd, 6)
                return resp
            except Exception as exc:
                last_exc = exc
                if not is_rate_limit_error(exc) or attempt == self.config.max_attempts - 1:
                    raise
                self.sleep_fn(self.config.base_delay_sec * (2 ** attempt))
        raise last_exc