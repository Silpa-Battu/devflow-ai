"""The contract every AI provider must follow. DevFlow code only talks to this interface,
so swapping Ollama for another provider later means writing one new class, nothing else."""
from abc import ABC, abstractmethod


class LLMError(Exception):
    """The model could not be reached, timed out, or returned unusable output."""


class LLMProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable model name, e.g. 'ollama/qwen3:8b'."""

    @abstractmethod
    def generate_json(self, system: str, prompt: str, schema: dict) -> dict:
        """Send a prompt and return the model's answer parsed as a JSON object."""
