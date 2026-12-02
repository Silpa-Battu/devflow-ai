"""Talks to a local Ollama server (http://127.0.0.1:11434 by default)."""
import json
import re
from typing import Optional

import httpx

from app.llm.base import LLMError, LLMProvider

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


class OllamaProvider(LLMProvider):
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float,
        temperature: float = 0.1,
        num_ctx: int = 8192,
        max_output_tokens: int = 800,
        transport: Optional[httpx.BaseTransport] = None,   # lets tests fake Ollama
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.max_output_tokens = max_output_tokens
        self.transport = transport

    @property
    def name(self) -> str:
        return f"ollama/{self.model}"

    def generate_json(self, system: str, prompt: str, schema: dict) -> dict:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "format": schema,          # Ollama forces the answer to match this JSON schema
            "think": False,            # Qwen3: skip the slow "thinking" phase
            "options": {
                "temperature": self.temperature,
                "num_ctx": self.num_ctx,
                "num_predict": self.max_output_tokens,
            },
        }
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.TimeoutException:
            raise LLMError(f"The model did not answer within {self.timeout:.0f} seconds.")
        except httpx.HTTPError as exc:
            raise LLMError(f"Could not reach Ollama at {self.base_url}: {exc}")

        if response.status_code != 200:
            raise LLMError(f"Ollama returned {response.status_code}: {response.text[:200]}")

        try:
            content = response.json()["message"]["content"]
        except (ValueError, KeyError, TypeError):
            raise LLMError("Ollama returned an unexpected response.")

        content = _THINK_BLOCK.sub("", content).strip()
        try:
            data = json.loads(content)
        except ValueError:
            raise LLMError("The model returned text that is not valid JSON.")
        if not isinstance(data, dict):
            raise LLMError("The model returned JSON, but not an object.")
        return data
