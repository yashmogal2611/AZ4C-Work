"""A tiny client for any OpenAI-compatible chat endpoint, with tool calling. Standard library only.

Set these (or put them in your shell profile):
    LLM_BASE_URL  e.g. http://localhost:11434/v1  (Ollama, free, on your laptop)
                  or https://<your-resource>.openai.azure.com/openai/v1  (Azure for Students)
    LLM_MODEL     e.g. qwen2.5:7b or llama3.1 (Ollama), or your Azure deployment name
    LLM_API_KEY   anything for Ollama; your key for Azure
    LLM_EXTRA     optional JSON added to every request, for a model's own settings,
                  e.g. {"reasoning_effort": "none"} (some GPT models need it for tool calls)

We run your agent with our own model settings, so don't hard-code yours.
For local testing, if LLM_* is unset and GEMINI_API_KEY is present, Gemini
(https://generativelanguage.googleapis.com/v1beta/openai) is used automatically.

    from llm import chat
    msg = chat([{"role": "user", "content": "hi"}], tools=TOOL_SCHEMAS)
    msg["content"], msg.get("tool_calls")   # tool_calls[i]["function"]["name"] / ["arguments"] (a JSON string)
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_OLLAMA_URL = "http://localhost:11434/v1"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"
DEFAULT_GROQ_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"
DEFAULT_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_GEMINI_MODEL = "gemini-flash-lite-latest"


def resolve_config() -> dict[str, str]:
    """Resolve endpoint settings from environment variables.

    Explicit LLM_* settings always take priority (for evaluators and custom endpoints).
    When LLM_* is unset and GEMINI_API_KEY is set, Gemini is used by default for
    local testing. GROQ_API_KEY remains supported for backwards compatibility.
    """
    explicit_url = (os.environ.get("LLM_BASE_URL") or "").strip()
    explicit_key = (os.environ.get("LLM_API_KEY") or "").strip()
    explicit_model = (os.environ.get("LLM_MODEL") or "").strip()
    groq_key = (os.environ.get("GROQ_API_KEY") or "").strip()
    gemini_key = (os.environ.get("GEMINI_API_KEY") or "").strip()

    if not explicit_url and not explicit_key and gemini_key:
        return {
            "base_url": DEFAULT_GEMINI_URL,
            "model": explicit_model or DEFAULT_GEMINI_MODEL,
            "api_key": gemini_key,
            "provider": "gemini",
        }
    if not explicit_url and explicit_key and gemini_key and explicit_key == gemini_key:
        return {
            "base_url": DEFAULT_GEMINI_URL,
            "model": explicit_model or DEFAULT_GEMINI_MODEL,
            "api_key": explicit_key,
            "provider": "gemini",
        }
    if not explicit_url and not explicit_key and groq_key:
        return {
            "base_url": DEFAULT_GROQ_URL,
            "model": explicit_model or DEFAULT_GROQ_MODEL,
            "api_key": groq_key,
            "provider": "groq",
        }
    provider = "custom"
    if "generativelanguage.googleapis.com" in explicit_url:
        provider = "gemini"
    elif "api.groq.com" in explicit_url:
        provider = "groq"
    elif not explicit_url and gemini_key:
        provider = "gemini"
    return {
        "base_url": (explicit_url or DEFAULT_OLLAMA_URL).rstrip("/"),
        "model": explicit_model or DEFAULT_OLLAMA_MODEL,
        "api_key": explicit_key or "ollama",
        "provider": provider if explicit_url or explicit_key or explicit_model or gemini_key else "ollama",
    }


def _post(url: str, body: dict, headers: dict, timeout: float) -> dict:
    """POST the chat and return the reply. Newer models (e.g. GPT-5-class on Azure) refuse `temperature` 0 and
    `max_tokens`: when the model says so, ask once more without them."""
    for attempt in range(2):
        req = urllib.request.Request(url, json.dumps(body).encode(), headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace") if e.code == 400 else ""
            if attempt or not any(k in detail for k in ("temperature", "max_tokens")):
                raise
            body = {k: v for k, v in body.items() if k not in ("temperature", "max_tokens")}
    raise AssertionError("unreachable")


def chat(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.0, timeout: int = 120) -> dict:
    """Send the chat and return the assistant's message: {"role": "assistant", "content": ..., "tool_calls": [...]}."""
    cfg = resolve_config()
    body = {"model": cfg["model"], "messages": messages, "temperature": temperature}
    if tools:
        body["tools"] = tools
    body.update(json.loads(os.environ.get("LLM_EXTRA") or "{}"))
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['api_key']}",
        "api-key": cfg["api_key"],
        "User-Agent": "BasketLane-SupportAgent/1.0",
    }
    return _post(f"{cfg['base_url']}/chat/completions", body, headers, timeout)["choices"][0]["message"]


if __name__ == "__main__":
    print(chat([{"role": "user", "content": "Say hello in five words."}]).get("content"))
