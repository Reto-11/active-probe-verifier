"""Model backends. Each takes a system prompt and a list of turns and returns text plus usage.

    claude-cli:MODEL     the `claude` command line, no tools, empty working directory
    anthropic:MODEL      Anthropic Messages API (ANTHROPIC_API_KEY)
    openai:MODEL         any OpenAI-compatible endpoint (OPENAI_BASE_URL, OPENAI_API_KEY)
    gguf:FILE            a local open-weight model through llama-cpp-python (CPU, temperature 0)
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import urllib.request


class ModelError(Exception):
    pass


def _post(url, headers, body):
    r = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", **headers})
    with urllib.request.urlopen(r, timeout=300) as f:
        return json.load(f)


# A subscription is used up to PLAN_CAP of any of its windows, and never beyond what it includes.
PLAN_CAP = float(os.environ.get("APVBENCH_PLAN_CAP", "0.8"))
_plan = {"stop": ""}


def note_plan(info):
    used = {k: w.get("utilization") or 0 for k, w in (info.get("unifiedWindows") or {}).items()}
    _plan["used"] = used
    if info.get("isUsingOverage"):
        _plan["stop"] = "the plan's included usage is spent"
    elif info.get("status") == "rejected" or any(u >= PLAN_CAP for u in used.values()):
        _plan["stop"] = f"plan usage {used} reached the cap {PLAN_CAP}"


def check_plan():
    if _plan["stop"]:
        raise ModelError("stopped: " + _plan["stop"])


_gguf = {}


def ask(model: str, system: str, turns: list[str], max_tokens: int = 4000) -> dict:
    """turns alternate user, assistant, user, ...; returns {text, input_tokens, output_tokens, usd, seconds}."""
    kind, _, name = model.partition(":")
    t = time.monotonic()
    msgs = [{"role": "user" if i % 2 == 0 else "assistant", "content": x} for i, x in enumerate(turns)]
    if kind == "claude-cli":
        prompt = turns[0] if len(turns) == 1 else "\n\n".join(
            ("" if i == 0 else "=== YOUR EARLIER REPLY ===\n" if i % 2 else "=== NEXT MESSAGE ===\n") + x for i, x in enumerate(turns))
        with tempfile.TemporaryDirectory() as cwd:
            check_plan()
            p = subprocess.run(["claude", "-p", "--model", name, "--tools", "", "--system-prompt", system, "--strict-mcp-config",
                                "--setting-sources", "", "--no-session-persistence", "--output-format", "stream-json", "--verbose"],
                               input=prompt, capture_output=True, text=True, cwd=cwd, timeout=900)
        r = {}
        for line in p.stdout.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "rate_limit_event":
                note_plan(d["rate_limit_info"])
            elif d.get("type") == "result":
                r = d
        if not r:
            raise ModelError((p.stdout + p.stderr)[-400:])
        if r.get("is_error") or r.get("subtype") != "success":
            raise ModelError(str(r.get("result"))[:400])
        used = list(r.get("modelUsage", {}))
        if used and not any(name in u for u in used):
            raise ModelError(f"answered by {used}, not {name}")
        u = r["usage"]
        return dict(text=r["result"], input_tokens=u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"],
                    output_tokens=u["output_tokens"], usd=r["total_cost_usd"], seconds=round(r["duration_api_ms"] / 1000, 2), stop=r.get("stop_reason"))
    if kind == "anthropic":
        r = _post("https://api.anthropic.com/v1/messages", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                  dict(model=name, max_tokens=max_tokens, system=system, messages=msgs))
        return dict(text="".join(b.get("text", "") for b in r["content"]), input_tokens=r["usage"]["input_tokens"],
                    output_tokens=r["usage"]["output_tokens"], usd=None, seconds=round(time.monotonic() - t, 2), stop=r["stop_reason"])
    if kind == "openai":
        r = _post(os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1") + "/chat/completions",
                  {"authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", "none")},
                  dict(model=name, messages=[{"role": "system", "content": system}, *msgs]))
        return dict(text=r["choices"][0]["message"]["content"], input_tokens=r["usage"]["prompt_tokens"],
                    output_tokens=r["usage"]["completion_tokens"], usd=None, seconds=round(time.monotonic() - t, 2), stop=r["choices"][0]["finish_reason"])
    if kind == "gguf":
        import llama_cpp
        m = _gguf.setdefault(name, None) or llama_cpp.Llama(name, n_ctx=16384, n_threads=os.cpu_count(), verbose=False)
        _gguf[name] = m
        r = m.create_chat_completion([{"role": "system", "content": system}, *msgs], temperature=0, max_tokens=max_tokens)
        return dict(text=r["choices"][0]["message"]["content"], input_tokens=r["usage"]["prompt_tokens"],
                    output_tokens=r["usage"]["completion_tokens"], usd=0.0, seconds=round(time.monotonic() - t, 2), stop=r["choices"][0]["finish_reason"])
    raise SystemExit(f"unknown model backend: {model}")
