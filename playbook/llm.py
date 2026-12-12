"""
LLM providers for the playbook agents.

GeminiLLM  calls the Gemini API (free tier) with the key from .env.
MockLLM    returns canned drafts so tests and demos run without a key.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass
class LLMResult:
    text: str
    model: str


class GeminiLLM:
    def __init__(self, model: str | None = None):
        from google import genai  # imported here so tests don't need the SDK

        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise SystemExit("GEMINI_API_KEY is missing. Add it to your .env file.")
        self.model = model or os.getenv("GEMINI_MODEL")
        if not self.model:
            raise SystemExit(
                "GEMINI_MODEL is missing. Run `python -m playbook.list_models` "
                "and add e.g. GEMINI_MODEL=<a flash model> to your .env file."
            )
        self.client = genai.Client(api_key=api_key)
        self.fallback = os.getenv("GEMINI_FALLBACK_MODEL")

    def generate(self, system: str, prompt: str, json_output: bool = False) -> LLMResult:
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.2,
            response_mime_type="application/json" if json_output else None,
        )
        models = [self.model] + ([self.fallback] if self.fallback else [])
        last_error = None
        for model in models:
            for attempt in range(4):
                try:
                    resp = self.client.models.generate_content(
                        model=model, contents=prompt, config=config
                    )
                    return LLMResult(text=resp.text or "", model=model)
                except errors.APIError as e:
                    last_error = e
                    if e.code in (429, 500, 503) and attempt < 3:   # rate limit / busy
                        wait = 15 * (attempt + 1)
                        print(f"  {model} returned {e.code}, retrying in {wait}s ...")
                        time.sleep(wait)
                        continue
                    break                                           # try the fallback model
            if model != models[-1]:
                print(f"  {model} unavailable, switching to fallback {models[-1]}")
        raise last_error


class MockLLM:
    """Deterministic stand-in. Produces drafts that pass or fail checks on purpose."""

    model = "mock"

    def __init__(self, responses: dict[str, str] | None = None):
        self.responses = responses or {}
        self.calls: list[str] = []

    def generate(self, system: str, prompt: str, json_output: bool = False) -> LLMResult:
        step = prompt.split()[0].lower()   # "Analyse" / "Draft" / "Write"
        self.calls.append(step)
        for key, text in self.responses.items():
            if key in prompt:
                return LLMResult(text=text, model=self.model)
        return LLMResult(text="Mock draft. Replace with a real model.", model=self.model)


def get_llm(provider: str):
    if provider == "gemini":
        return GeminiLLM()
    if provider == "mock":
        return MockLLM()
    raise SystemExit(f"unknown provider: {provider}")
