"""LLM clients. The agent only needs one method: chat(messages) -> Completion.

`OpenAICompatLLM` talks to any server with the OpenAI chat-completions API:
llama.cpp's server (used for all measured results), Ollama, vLLM, or a hosted API.
`ScriptedLLM` replays canned replies so the whole agent can be tested offline.
"""
from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx


class LLMError(Exception):
    pass


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    model: str


class OpenAICompatLLM:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        json_mode: bool = True,
        temperature: float = 0.0,
        max_tokens: int = 512,
        timeout_s: float = 300.0,
    ):
        self.base_url = (base_url or os.environ.get("STEPWISE_BASE_URL", "http://127.0.0.1:8080/v1")).rstrip("/")
        self.model = model or os.environ.get("STEPWISE_MODEL", "local")
        self.api_key = api_key or os.environ.get("STEPWISE_API_KEY", "none")
        self.json_mode = json_mode
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = httpx.Client(timeout=timeout_s)

    def chat(self, messages: list[dict], schema: dict | None = None) -> Completion:
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "seed": 0,
        }
        if self.json_mode:
            # Constrained decoding: the server turns the JSON schema into a grammar and only
            # allows tokens that keep the output valid against it. This is the format used by
            # llama.cpp's servers (both the C++ server and llama-cpp-python).
            body["response_format"] = {"type": "json_object", **({"schema": schema} if schema else {})}
        t = time.perf_counter()
        try:
            r = self._client.post(
                f"{self.base_url}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"LLM request failed: {e}") from e
        data = r.json()
        usage = data.get("usage") or {}
        return Completion(
            text=data["choices"][0]["message"].get("content") or "",
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            latency_s=time.perf_counter() - t,
            model=data.get("model", self.model),
        )


class ScriptedLLM:
    """Test double. Each reply is a string or a function of the message list."""

    def __init__(self, replies: list[str | Callable[[list[dict]], str]], model: str = "scripted"):
        self.replies = list(replies)
        self.model = model
        self.calls: list[list[dict]] = []
        self.schemas: list[dict | None] = []

    def chat(self, messages: list[dict], schema: dict | None = None) -> Completion:
        self.schemas.append(schema)
        self.calls.append([dict(m) for m in messages])
        if not self.replies:
            raise LLMError("ScriptedLLM ran out of replies")
        r = self.replies.pop(0)
        text = r(messages) if callable(r) else r
        n_in = sum(len(m["content"].split()) for m in messages)
        return Completion(text, n_in, len(text.split()), 0.0, self.model)
