"""A small client for OpenAI-compatible chat APIs. Tries each provider in turn."""

import logging
from dataclasses import dataclass

import httpx

from app.config import LLMProvider, settings

log = logging.getLogger("twiggy.llm")


class NoModelAvailable(Exception):
    """No provider is configured, or every one failed. Genie then uses its rules."""


@dataclass
class Reply:
    message: dict
    provider: LLMProvider
    input_tokens: int
    output_tokens: int

    @property
    def cost_usd(self) -> float:
        return (self.input_tokens * self.provider.input_price
                + self.output_tokens * self.provider.output_price) / 1_000_000


async def complete(messages: list[dict], tools: list[dict],
                   providers: list[LLMProvider] | None = None) -> Reply:
    providers = settings.llm_providers if providers is None else providers
    for provider in providers:
        try:
            return await _call(provider, messages, tools)
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as error:
            # Usually a used-up free quota (429). Never retry in a loop, just move on.
            status = getattr(getattr(error, "response", None), "status_code", "")
            log.warning("%s failed: %s %s", provider.name, type(error).__name__, status)
    raise NoModelAvailable


async def _call(provider: LLMProvider, messages: list[dict], tools: list[dict]) -> Reply:
    body = {"model": provider.model, "messages": _portable(messages, provider), "tools": tools,
            "tool_choice": "auto", "temperature": 0.2}
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(f"{provider.base_url}/chat/completions", json=body,
                                     headers={"Authorization": f"Bearer {provider.api_key}"})
        response.raise_for_status()
    data = response.json()
    message = data["choices"][0]["message"]
    usage = data.get("usage") or {}
    return Reply(message, provider, usage.get("prompt_tokens", 0),
                 usage.get("completion_tokens", 0))


def _portable(messages: list[dict], provider: LLMProvider) -> list[dict]:
    """Gemini adds private fields (thought signatures) that it needs back, but others reject."""
    if provider.name == "gemini":
        return messages
    clean = []
    for message in messages:
        message = {k: v for k, v in message.items() if k != "extra_content"}
        if calls := message.get("tool_calls"):
            message["tool_calls"] = [{k: v for k, v in c.items() if k != "extra_content"}
                                     for c in calls]
        clean.append(message)
    return clean
