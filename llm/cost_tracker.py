from dataclasses import dataclass, asdict

import litellm

DEFAULT_PRICING_PER_1M = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
}


@dataclass
class TokenUsageRecord:
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    role_name: str = "default"


class CostTracker:
    def __init__(self):
        self.records: list[TokenUsageRecord] = []

    @staticmethod
    def compute_cost_usd(provider: str, model: str, prompt_tokens: int,
                         completion_tokens: int, raw_response: dict | None = None) -> float:
        if provider == "ollama":
            return 0.0
        if raw_response:
            try:
                return round(float(litellm.completion_cost(completion_response=raw_response)), 8)
            except Exception:
                pass
        short_name = model.split("/")[-1]
        p_in, p_out = DEFAULT_PRICING_PER_1M.get(short_name, (0.0, 0.0))
        cost = (prompt_tokens / 1_000_000) * p_in + (completion_tokens / 1_000_000) * p_out
        return round(cost, 8)

    def record_response(self, provider: str, model: str, response: dict,
                        role_name: str = "default") -> TokenUsageRecord:
        usage = response.get("usage") or {}
        p_tok = int(usage.get("prompt_tokens") or 0)
        c_tok = int(usage.get("completion_tokens") or 0)
        t_tok = int(usage.get("total_tokens") or (p_tok + c_tok))
        cost = self.compute_cost_usd(provider, model, p_tok, c_tok, raw_response=response)
        rec = TokenUsageRecord(provider, model, p_tok, c_tok, t_tok, cost, role_name)
        self.records.append(rec)
        return rec

    def summary(self) -> dict:
        return {
            "calls": len(self.records),
            "prompt_tokens": sum(r.prompt_tokens for r in self.records),
            "completion_tokens": sum(r.completion_tokens for r in self.records),
            "total_tokens": sum(r.total_tokens for r in self.records),
            "total_cost_usd": round(sum(r.cost_usd for r in self.records), 6),
            "records": [asdict(r) for r in self.records],
        }