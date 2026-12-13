import os
from pathlib import Path
from typing import Any, Sequence, TypeVar

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = (ROOT / ".env", ROOT / "server" / ".env")

for env_file in ENV_FILES:
    if env_file.exists():
        load_dotenv(env_file, override=False)

DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_MODEL = "nvidia/nemotron-3.5-bolt-e4b"
DEFAULT_FALLBACK_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"

T = TypeVar("T", bound=BaseModel)


def get_api_key() -> str:
    return (os.getenv("NIM_KEY") or os.getenv("NVIDIA_API_KEY") or "").strip()


def get_base_url() -> str:
    return os.getenv("NIM_BASE_URL", DEFAULT_BASE_URL)


def get_model_name() -> str:
    return os.getenv("NIM_MODEL", DEFAULT_MODEL)


def get_fallback_model_name() -> str:
    return os.getenv("NIM_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL)


def is_llm_configured() -> bool:
    return bool(get_api_key())


def build_llm(
    *,
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 512,
    max_retries: int = 1,
) -> ChatOpenAI:
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("NIM_KEY is not set in .env or server/.env")

    return ChatOpenAI(
        model=model or get_model_name(),
        base_url=get_base_url(),
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=90,
        max_retries=max_retries,
    )


def structured_invoke(
    schema: type[T],
    messages: Sequence[Any],
    *,
    max_tokens: int = 768,
) -> T:
    errors: list[str] = []
    tried: set[str] = set()

    for model_name in (get_model_name(), get_fallback_model_name()):
        if not model_name or model_name in tried:
            continue
        tried.add(model_name)
        try:
            model = build_llm(
                model=model_name,
                max_tokens=max_tokens,
                max_retries=0,
            )
            structured = model.with_structured_output(
                schema,
                method="function_calling",
            )
            result = structured.invoke(messages)
            if not isinstance(result, schema):
                raise RuntimeError(
                    f"Model returned no structured {schema.__name__} output."
                )
            return result
        except Exception as exc:
            errors.append(f"{model_name}: {type(exc).__name__}: {exc}")

    raise RuntimeError("Structured model call failed. " + " | ".join(errors))
