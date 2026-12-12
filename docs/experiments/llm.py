"""Shared OpenAI-compatible client for the experiments.

"OpenAI" here means the `openai` SDK and `langchain-openai` ChatOpenAI client. Both are
pointed at NVIDIA's OpenAI-compatible NIM endpoint. The key can live in either the
repository .env or server/.env.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = (ROOT / ".env", ROOT / "server" / ".env")

for env_file in ENV_FILES:
    if env_file.exists():
        load_dotenv(env_file, override=False)

DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_MODEL = "nvidia/nemotron-3.5-bolt-e4b"


def get_api_key() -> str:
    return (os.getenv("NIM_KEY") or os.getenv("NVIDIA_API_KEY") or "").strip()


def get_base_url() -> str:
    return os.getenv("NIM_BASE_URL", DEFAULT_BASE_URL)


def get_model_name() -> str:
    return os.getenv("NIM_MODEL", DEFAULT_MODEL)


def is_llm_configured() -> bool:
    return bool(get_api_key())


def build_llm(*, temperature: float = 0.0, max_tokens: int = 512) -> ChatOpenAI:
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("NIM_KEY is not set in .env or server/.env")

    return ChatOpenAI(
        model=get_model_name(),
        base_url=get_base_url(),
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=60,
        max_retries=1,
    )
