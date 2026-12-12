"""Experiment 06: raw OpenAI Python SDK, matching the simple client pattern.

Run:
    uv run --project server python docs/experiments/06_openai_raw.py
"""

from openai import OpenAI

from llm import get_api_key, get_base_url, get_model_name


def main() -> None:
    client = OpenAI(api_key=get_api_key(), base_url=get_base_url())
    response = client.chat.completions.create(
        model=get_model_name(),
        messages=[{"role": "user", "content": "hey there"}],
        max_tokens=64,
        temperature=0,
    )
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()
