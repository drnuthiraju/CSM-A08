import os

import litellm

import config


def resolve_litellm_model(model_name: str, provider: str | None = None) -> tuple[str, str]:
    """Normalize model string into (provider, litellm_model_id)."""
    prov = (provider or config.LLM_PROVIDER or "gemini").lower()
    if "/" in model_name:
        prefix = model_name.split("/", 1)[0].lower()
        return prefix, model_name
    if prov == "ollama":
        return "ollama", f"ollama/{model_name}"
    if prov == "openai" or model_name.startswith(("gpt-", "o1", "o3")):
        return "openai", model_name
    return "gemini", f"gemini/{model_name}"


class LLMProvider:
    """Configurable multi-provider LLM interface powered by LiteLLM."""

    def __init__(self, provider: str | None = None, ollama_base_url: str | None = None):
        self.provider = (provider or config.LLM_PROVIDER).lower()
        self.ollama_base_url = ollama_base_url or config.OLLAMA_BASE_URL

    def complete(self, model_name: str, messages: list[dict],
                 tools: list[dict] | None = None, temperature: float = 0.2) -> dict:
        prov, litellm_model = resolve_litellm_model(model_name, self.provider)
        kwargs = {"model": litellm_model, "messages": messages, "temperature": temperature}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if prov == "ollama":
            kwargs["api_base"] = self.ollama_base_url
        elif prov == "gemini" and config.GEMINI_API_KEY:
            os.environ.setdefault("GEMINI_API_KEY", config.GEMINI_API_KEY)
        elif prov == "openai" and config.OPENAI_API_KEY:
            os.environ.setdefault("OPENAI_API_KEY", config.OPENAI_API_KEY)
        response = litellm.completion(**kwargs)
        return response.model_dump() if hasattr(response, "model_dump") else dict(response)