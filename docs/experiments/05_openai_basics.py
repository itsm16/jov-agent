"""Experiment 05: check the OpenAI-compatible model end to end.

This checks the three model capabilities the agent depends on:

1. Plain chat.
2. Structured output through a Pydantic schema.
3. Tool calling through a LangChain @tool.

Run:
    uv run --project server python docs/experiments/05_openai_basics.py
"""

from langchain_core.tools import tool
from pydantic import BaseModel

from llm import build_llm, get_model_name


class CityInfo(BaseModel):
    city: str
    country: str


@tool
def get_market_size(city: str) -> str:
    """Return a fake hiring market size for a city."""
    return f"{city}: 1200 relevant postings (fake data)"


def main() -> None:
    print(f"Model: {get_model_name()}")
    model = build_llm(max_tokens=256)

    chat = model.invoke("Reply with exactly: OK")
    print("\n1. Chat")
    print(repr(chat.content))

    structured = model.with_structured_output(CityInfo, method="function_calling")
    parsed = structured.invoke("Extract the city and country from: Data Analyst, Bangalore, India.")
    print("\n2. Structured output")
    print(parsed)

    with_tools = model.bind_tools([get_market_size])
    response = with_tools.invoke("Use the tool to get the hiring market size for Austin.")
    print("\n3. Tool calling")
    print(response.tool_calls)

    if response.tool_calls:
        call = response.tool_calls[0]
        print("Tool result:", get_market_size.invoke(call["args"]))


if __name__ == "__main__":
    main()
