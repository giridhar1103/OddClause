"""Model client. Which model answers is configuration, not code.

Providers are listed in a JSON file outside the repository:

  {"roles": {"answer": "main", "terms": "main", "judge": "other"},
   "providers": {"main": {"type": "openai", "base_url": "...", "model": "...",
                          "api_key_env": "..."}}}

Types: `openai` for any OpenAI-compatible endpoint (Groq, Ollama, vLLM and so on), `anthropic` for
the Messages API, and `command` for a local runtime that reads a prompt on stdin. A role may name a
list of providers; later ones are tried when earlier ones fail.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import httpx

from . import runs
from .config import settings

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


def _openai(p: dict, system: str, prompt: str, schema: dict) -> tuple[str, int, int]:
    body = {"model": p["model"], "max_tokens": p.get("max_tokens", 4000), "temperature": 0,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "reply", "schema": schema, "strict": p.get("strict", False)}}}
    key = os.environ.get(p.get("api_key_env", ""), "")
    r = httpx.post(p["base_url"].rstrip("/") + "/chat/completions", json=body,
                   headers={"Authorization": f"Bearer {key}"},
                   timeout=p.get("timeout", 90))
    if r.status_code >= 400:
        raise LLMError(f"provider returned {r.status_code}")
    d = r.json()
    u = d.get("usage") or {}
    return (d["choices"][0]["message"]["content"] or "", u.get("prompt_tokens", 0),
            u.get("completion_tokens", 0))


def _anthropic(p: dict, system: str, prompt: str, schema: dict) -> tuple[str, int, int]:
    r = httpx.post(p.get("base_url", "https://api.anthropic.com") + "/v1/messages",
                   headers={"x-api-key": os.environ.get(p.get("api_key_env", ""), ""),
                            "anthropic-version": "2023-06-01"},
                   json={"model": p["model"], "max_tokens": p.get("max_tokens", 4000),
                         "system": system, "messages": [{"role": "user", "content": prompt}]},
                   timeout=p.get("timeout", 90))
    if r.status_code >= 400:
        raise LLMError(f"provider returned {r.status_code}")
    d = r.json()
    u = d.get("usage") or {}
    return ("".join(b.get("text", "") for b in d["content"]), u.get("input_tokens", 0),
            u.get("output_tokens", 0))


def _command(p: dict, system: str, prompt: str, schema: dict) -> tuple[str, int, int]:
    if p.get("system_in_prompt"):
        prompt = f"{system}\n\n{prompt}"
    with tempfile.TemporaryDirectory() as td:
        schema_file, out_file = Path(td, "schema.json"), Path(td, "out.txt")
        schema_file.write_text(json.dumps(schema))
        values = {"{system}": system, "{model}": p.get("model", ""), "{out_file}": str(out_file),
                  "{schema_file}": str(schema_file), "{schema_json}": json.dumps(schema)}
        argv = [values.get(a, a) for a in p["argv"]]
        # The runtime gets only what it needs, never this service's own secrets.
        env = {k: v for k, v in os.environ.items() if not k.startswith("ODDCLAUSE_")}
        try:
            proc = subprocess.run(argv, input=prompt, capture_output=True, text=True, cwd=td,
                                  timeout=p.get("timeout", 120), env=env)
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            raise LLMError(f"runtime failed: {type(e).__name__}") from e
        out = out_file.read_text() if out_file.exists() else proc.stdout
    if p.get("parse") != "json_result":
        if proc.returncode and not out.strip():
            raise LLMError("runtime exited with an error")
        return out, 0, 0
    try:
        d = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise LLMError("runtime returned no result") from e
    if d.get("is_error"):
        raise LLMError(f"runtime error: {d.get('subtype')}")
    u = d.get("usage") or {}
    # Cached input is counted too. It is cheaper, but a retry reads its whole prompt from the cache, and leaving that
    # out made some runs look far cheaper than they were.
    tin = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    structured = d.get("structured_output")
    return (json.dumps(structured) if structured else d.get("result", ""), tin,
            u.get("output_tokens", 0))


_TYPES = {"openai": _openai, "anthropic": _anthropic, "command": _command}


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
                    text, tin, tout = _TYPES[p["type"]](p, system, prompt, schema)
                runs.spent(tin + tout)
                return Reply(_parse(text, schema), p.get("label", p.get("model", "")),
                             round((time.perf_counter() - t0) * 1000), tin, tout)
            except (LLMError, httpx.HTTPError, KeyError) as e:
                last = e
                if attempt == 0:
                    time.sleep(1.5)
    raise LLMError(str(last))
