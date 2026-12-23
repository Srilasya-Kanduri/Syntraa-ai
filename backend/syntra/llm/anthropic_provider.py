"""Claude Messages API client using only the Python standard library.

Notes for current Claude models:
* Forced tool use (tool_choice "tool"/"any") is rejected by Sonnet 5.6 and Opus 5.6, so
  only "auto" is used and callers verify that the expected tool was actually called.
* Thinking blocks must be passed back unchanged, so callers append `response.content` whole.
"""
from __future__ import annotations

import asyncio
import json
import random
import urllib.error
import urllib.request

from .base import LLMError, LLMProvider, LLMResponse

RETRYABLE = {408, 409, 429, 500, 502, 503, 504, 529}


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, settings):
        self.settings = settings

    def _post(self, payload: dict) -> dict:
        request = urllib.request.Request(
            f"{self.settings.base_url}/v1/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={"content-type": "application/json", "x-api-key": self.settings.api_key,
                     "anthropic-version": "2023-06-01"},
            method="POST")
        with urllib.request.urlopen(request, timeout=self.settings.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))

    async def complete(self, *, system, messages, tools, model) -> LLMResponse:
        payload = {"model": model, "max_tokens": self.settings.max_tokens, "system": system,
                   "messages": messages, "tools": tools, "tool_choice": {"type": "auto"}}
        if self.settings.effort:
            payload["output_config"] = {"effort": self.settings.effort}
        for attempt in range(self.settings.max_retries + 1):
            delay = min(2 ** attempt, 20) + random.random()
            try:
                body = await asyncio.to_thread(self._post, payload)
                break
            except urllib.error.HTTPError as error:
                detail = self._error_detail(error)
                if error.code not in RETRYABLE or attempt == self.settings.max_retries:
                    raise LLMError(f"Claude API error {error.code}: {detail}") from None
                retry_after = error.headers.get("retry-after")
                if retry_after and retry_after.isdigit():
                    delay = min(int(retry_after), 60)
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as error:
                if attempt == self.settings.max_retries:
                    raise LLMError(f"Could not reach the Claude API: {getattr(error, 'reason', error)}") from None
            await asyncio.sleep(delay)

        stop = body.get("stop_reason") or ""
        if stop == "refusal":
            raise LLMError("The model declined this request")
        if stop == "max_tokens":
            raise LLMError("The model hit the token limit. Increase SYNTRA_MAX_TOKENS in .env")
        return LLMResponse(content=body.get("content", []), stop_reason=stop, usage=body.get("usage", {}))

    @staticmethod
    def _error_detail(error: urllib.error.HTTPError) -> str:
        try:
            return json.loads(error.read().decode("utf-8"))["error"]["message"][:300]
        except Exception:  # the body is not always JSON
            return str(error.reason)
