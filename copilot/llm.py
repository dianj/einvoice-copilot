"""The LLM call: an async OpenAI-compatible client (LM Studio) that returns JSON matching a schema.

Every node that needs the model asks for **structured output** (`response_format: json_schema`, which LM Studio
enforces with a grammar), so the graph reads fields, not prose. Anything the model returns is still checked in code
by the caller: the schema says what shape is allowed, the node decides what is true.
"""
import asyncio
import json
import logging
import re
import time
import weakref
from dataclasses import dataclass

from openai import AsyncOpenAI

from copilot import answer_cache, config, observability

log = logging.getLogger("copilot.llm")


class LLMError(Exception):
    """The model could not be reached or did not return JSON of the requested shape."""


@dataclass
class LLMResult:
    data: dict
    raw: str
    ms: int
    tokens_in: int | None
    tokens_out: int | None
    cached: bool = False


# One client per event loop: an httpx connection pool must not be shared across loops (tests start new loops).
_clients: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, tuple[str, AsyncOpenAI]]" = (
    weakref.WeakKeyDictionary())


def _client() -> AsyncOpenAI:
    loop = asyncio.get_running_loop()
    cached = _clients.get(loop)
    if cached is None or cached[0] != config.LLM_BASE_URL:  # the base URL can change in tests
        cached = (config.LLM_BASE_URL, AsyncOpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
                                                   timeout=config.LLM_TIMEOUT_SECONDS, max_retries=0))
        _clients[loop] = cached
    return cached[1]


# Qwen 3.8 27B UD-Q3_K_XL sometimes writes a draft and a second "</think>" although the prompt already closed the think
# block (reasoning off); LM Studio leaves both in the content. Only the text after the last closing tag is the answer.
THINK_TAG = re.compile(r"</?think>")
JSON_AFTER_TAG = re.compile(r"</think>\s*(?=\{)")


def strip_reasoning(text: str) -> str:
    if not text or "think>" not in text:
        return text
    before, closing, after = text.rpartition("</think>")
    if closing and not after.strip():
        return strip_reasoning(before)   # a tag at the very end: the answer is before it
    return THINK_TAG.sub("", after).strip()


def _after_draft(text: str) -> str | None:
    """The JSON after a draft (prose or JSON) and its closing tag, or None when there is no such tag."""
    found = list(JSON_AFTER_TAG.finditer(text))
    return text[found[-1].end():] if found else None


def _loads(text: str):
    """json.loads, or on failure the JSON after a draft and its closing tag (a JSON draft too)."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        after = _after_draft(text)
        if after is None:
            raise
        return json.loads(after)


def _clean(value):
    """strip_reasoning on every string of a parsed answer."""
    if isinstance(value, str):
        return strip_reasoning(value)
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return value


def parse_json(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):  # tolerate a markdown fence if a model adds one anyway
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = _loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError(f"the model did not return JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMError("the model returned JSON that is not an object")
    return _clean(data)


async def complete_json(system: str, user: str, schema: dict, name: str, max_tokens: int = 1500,
                        cache: bool = False) -> LLMResult:
    """One chat completion that must return a JSON object matching `schema`. With `cache` (and ANSWER_CACHE on),
    an identical earlier request is answered from copilot.answer_cache without calling the model."""
    cache_key = answer_cache.key(system, user, schema, name, max_tokens) if cache and config.ANSWER_CACHE else None
    if cache_key:
        hit = await answer_cache.get(cache_key)
        if hit is not None:
            log.info("llm %s: from the cache", name)
            return LLMResult(data=hit["data"], raw=hit["raw"], ms=0, tokens_in=None, tokens_out=None, cached=True)
    extra = {"reasoning_effort": config.LLM_REASONING_EFFORT} if config.LLM_REASONING_EFFORT else {}
    start = time.perf_counter()
    try:
        response = await _client().chat.completions.create(
            model=config.LLM_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0,
            max_tokens=max_tokens,
            response_format={"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}},
            **extra,
        )
    except Exception as exc:  # connection refused, timeout, HTTP 500 ...: one friendly error for the graph
        raise LLMError(f"the model request failed ({type(exc).__name__})") from exc
    ms = int((time.perf_counter() - start) * 1000)
    raw = response.choices[0].message.content or ""
    usage = response.usage
    log.info("llm %s: %d ms, %s -> %s tokens", name, ms, usage.prompt_tokens if usage else "?",
             usage.completion_tokens if usage else "?")
    observability.add_tokens(usage.prompt_tokens if usage else None, usage.completion_tokens if usage else None)
    data = parse_json(raw)
    if cache_key:
        await answer_cache.put(cache_key, data, raw, name)
    return LLMResult(data=data, raw=raw, ms=ms, tokens_in=usage.prompt_tokens if usage else None,
                     tokens_out=usage.completion_tokens if usage else None)
