from llm.provider import resolve_litellm_model
from llm.tools import build_default_tool_registry
from llm.cost_tracker import CostTracker


def test_provider_model_resolution():
    assert resolve_litellm_model("llama3.1", "ollama") == ("ollama", "ollama/llama3.1")
    assert resolve_litellm_model("gpt-4o-mini", "openai") == ("openai", "gpt-4o-mini")
    assert resolve_litellm_model("gemini-2.5-flash", "gemini") == (
        "gemini", "gemini/gemini-2.5-flash"
    )


def test_tool_registry_sandboxed_paths(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    reg = build_default_tool_registry(str(tmp_path))
    assert "x = 1" in reg.execute("read_file", {"path": "app.py"})
    assert "escapes" in reg.execute("read_file", {"path": "../secret.txt"})


def test_cost_tracker_math():
    ct = CostTracker()
    ct.record_response(
        "ollama", "ollama/llama3.1",
        {"usage": {"prompt_tokens": 500, "completion_tokens": 100}}
    )
    ct.record_response(
        "openai", "gpt-4o-mini",
        {"usage": {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000}}
    )
    s = ct.summary()
    assert s["total_tokens"] == 2_000_600
    assert abs(s["total_cost_usd"] - 0.75) < 1e-6