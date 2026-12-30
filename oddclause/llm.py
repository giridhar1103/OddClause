"""Model client, built on LangChain chat models. Which model answers is configuration, not code.

Providers are listed in a JSON file outside the repository:

  {"roles": {"answer": "main", "terms": "main", "judge": "other"},
   "providers": {"main": {"type": "openai", "base_url": "...", "model": "...",
                          "api_key_env": "..."}}}

Types: `anthropic` for the Claude API (`ChatAnthropic`), and `openai` for the OpenAI API or any compatible
endpoint such as Groq, Ollama or vLLM (`ChatOpenAI`). Keys are read from the environment variable named by
`api_key_env`. A role may name a list of providers; later ones are tried when earlier ones fail.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import runs
from .config import settings

if TYPE_CHECKING:
    from langchain_core.language_models import BaseChatModel

_slots = threading.BoundedSemaphore(int(os.environ.get("ODDCLAUSE_LLM_CONCURRENCY", "3")))


class LLMError(Exception):
    pass


class OverBudget(LLMError):
    """Today's model budget is spent. Trying again later today won't help."""


@dataclass
class Reply:
    data: dict
    model: str
    ms: int
    tokens_in: int = 0
    tokens_out: int = 0


@lru_cache(1)
def config() -> dict:
    path = Path(settings.providers)
    if not path.is_file():
        raise LLMError("no model provider is configured")
    return json.loads(path.read_text())


def _chain(role: str) -> list[dict]:
    cfg = config()
    names = cfg["roles"].get(role) or cfg["roles"]["answer"]
    return [cfg["providers"][n] for n in ([names] if isinstance(names, str) else names)]


def label(role: str) -> str:
    """The name shown to visitors. Empty when no provider is set up."""
    try:
        p = _chain(role)[0]
    except LLMError:
        return ""
    return p.get("label", p.get("model", ""))


_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}
# Stop reasons that mean the reply is cut short, declined, or not what the schema asked for.
_UNUSABLE = {"refusal", "content_filter", "max_tokens", "length", "model_context_window_exceeded",
             "schema_enforcement_failed"}


@lru_cache(16)
def _build(entry: str) -> BaseChatModel:
    """Vendor packages take seconds to load, so only the one in use is imported, at its first call."""
    p = json.loads(entry)
    kind = p.get("type")
    if kind not in _KEYS:
        raise LLMError(f"unknown provider type {kind!r}")
    name = p.get("api_key_env", _KEYS[kind])
    key = os.environ.get(name, "")
    if not key:
        if kind == "anthropic" or not p.get("base_url"):
            raise LLMError(f"{name} is not set")
        key = "unused"   # local endpoints such as Ollama take any key
    # ask() retries and moves down the chain itself, so the client does not retry underneath it.
    args: dict[str, Any] = {"model": p["model"], "api_key": key, "timeout": p.get("timeout", 120), "max_retries": 0}
    if p.get("base_url"):
        args["base_url"] = p["base_url"]
    if kind == "anthropic":
        if p.get("effort"):
            args["effort"] = p["effort"]
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(max_tokens=p.get("max_tokens", 16000), **args)
    if p.get("effort"):
        args["reasoning_effort"] = p["effort"]
    if p.get("max_tokens"):
        args["max_tokens"] = p["max_tokens"]
    if "temperature" in p:
        args["temperature"] = p["temperature"]
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(**args)


def _call(p: dict, system: str, prompt: str, schema: dict) -> tuple[str, int, int]:
    """One schema-constrained call: the reply text, then tokens in and out."""
    model = _build(json.dumps(p, sort_keys=True)).with_structured_output(
        {"title": "reply", **schema}, method="json_schema", include_raw=True)
    try:
        out = model.invoke([("system", system), ("human", prompt)])
    except Exception as e:   # each vendor SDK has its own error classes
        # Only the kind of failure: the full message can repeat the document text that was sent.
        raise LLMError(f"provider returned {getattr(e, 'status_code', None) or type(e).__name__}") from e
    reply = out["raw"]
    used = reply.usage_metadata or {}
    tin, tout = used.get("input_tokens", 0), used.get("output_tokens", 0)
    stop = reply.response_metadata.get("stop_reason") or reply.response_metadata.get("finish_reason")
    if stop in _UNUSABLE:
        runs.spent(tin + tout)   # an unusable reply is still billed
        raise LLMError(f"unusable reply: {stop}")
    return (json.dumps(out["parsed"]) if out["parsed"] is not None else reply.text), tin, tout


def _parse(text: str, schema: dict) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise LLMError("no JSON in reply")
    try:
        d = json.loads(m.group())
    except json.JSONDecodeError as e:
        raise LLMError("invalid JSON in reply") from e
    missing = [k for k in schema.get("required", []) if k not in d]
    if missing:
        raise LLMError(f"reply is missing {', '.join(missing)}")
    return d


def ask(role: str, system: str, prompt: str, schema: dict) -> Reply:
    if runs.over_budget():
        raise OverBudget("today's model budget is used up")
    last: Exception | None = None
    plain = prompt
    for p in _chain(role):
        # Sending the schema twice costs tokens on every call, so it is only written out for providers that
        # can't enforce one.
        prompt = plain if p.get("enforces_schema") else (
            f"{plain}\n\nReply with one JSON object matching this schema and nothing else:\n{json.dumps(schema)}")
        for attempt in range(2):
            t0 = time.perf_counter()
            try:
                with _slots:
                    text, tin, tout = _call(p, system, prompt, schema)
                runs.spent(tin + tout)
                return Reply(_parse(text, schema), p.get("label", p.get("model", "")),
                             round((time.perf_counter() - t0) * 1000), tin, tout)
            except (LLMError, KeyError) as e:
                last = e
                if attempt == 0:
                    time.sleep(1.5)
    raise LLMError(str(last))
