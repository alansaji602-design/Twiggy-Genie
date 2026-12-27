"""All settings come from environment variables. Nothing secret lives in code."""

import os
from dataclasses import dataclass, field
from pathlib import Path

DATASET_DIR = Path(__file__).resolve().parents[1] / "dataset"


@dataclass(frozen=True)
class LLMProvider:
    """Any OpenAI-compatible chat completions endpoint."""

    name: str
    base_url: str
    api_key: str
    model: str
    # List price in USD per million tokens, used only to report cost in the evals.
    input_price: float = 0.0
    output_price: float = 0.0


def _llm_providers() -> list[LLMProvider]:
    """Providers in the order they are tried. Genie still works when there are none."""
    providers = []
    if key := os.getenv("GEMINI_API_KEY"):
        providers.append(
            LLMProvider(
                name="gemini",
                base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                api_key=key,
                model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite",
                input_price=float(os.getenv("GEMINI_INPUT_PRICE") or 0),
                output_price=float(os.getenv("GEMINI_OUTPUT_PRICE") or 0),
            )
        )
    if key := os.getenv("GROQ_API_KEY"):
        providers.append(
            LLMProvider(
                name="groq",
                base_url="https://api.groq.com/openai/v1",
                api_key=key,
                model=os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b",
                input_price=float(os.getenv("GROQ_INPUT_PRICE") or 0),
                output_price=float(os.getenv("GROQ_OUTPUT_PRICE") or 0),
            )
        )
    return providers


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    secret_key: str = field(default_factory=lambda: os.getenv("TWIGGY_SECRET_KEY", ""))
    secure_cookies: bool = field(default_factory=lambda: bool(os.getenv("VERCEL")))
    llm_providers: list[LLMProvider] = field(default_factory=_llm_providers)

    session_hours: int = 24 * 7
    mcp_token_hours: int = 24

    # Commerce rules
    confirmation_minutes: int = 5
    high_value_limit: int = 2000
    max_quantity: int = 20

    # Delivery model: straight-line distance x road factor, at an average city speed
    road_factor: float = 1.3
    speed_kmph: float = 25.0

    # Order simulator: seconds after placing the order when each stage starts
    stage_seconds: tuple = (("ACCEPTED", 30), ("PREPARING", 60),
                            ("OUT_FOR_DELIVERY", 120), ("DELIVERED", 180))


settings = Settings()
