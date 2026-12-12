# 05 — OpenAI basics

Program: [`../experiments/05_openai_basics.py`](../experiments/05_openai_basics.py)

## What it is really doing

| What we write | Simple meaning | Technical name | Why it helps the agent |
|---|---|---|---|
| `build_llm()` | We open a client that can talk to the model | `ChatOpenAI` with base URL + key | Confirms the endpoint and credentials work |
| `invoke("Reply with exactly: OK")` | We send a normal chat message | Chat completion | Tests the basic path |
| `with_structured_output(CityInfo)` | We ask for a typed object instead of prose | Pydantic schema + function calling | Removes free-text parsing from the agent |
| `bind_tools([get_market_size])` | We give the model a tool it may choose | Tool binding | Proves jobs search can be model-driven |
| `response.tool_calls` | We read which tool the model picked | Tool call list | Lets the graph execute the right API call |

## Configuration

The client uses `langchain-openai`'s `ChatOpenAI`, which speaks the OpenAI API to NVIDIA's
OpenAI-compatible endpoint. The key is read from `server/.env`.

## What to observe

```bash
uv run --project server python server/docs/experiments/05_openai_basics.py
```

Expected shape:

```text
1. Chat
'OK'

2. Structured output
city='Bangalore' country='India'

3. Tool calling
[{'name': 'get_market_size', 'args': {'city': 'Austin'}, ...}]
Tool result: Austin: 1200 relevant postings (fake data)
```

Exact text can vary between runs and models.

## Graph

```text
+----------------+
|  build_llm()   |
+--------+-------+
         |
    +----+----+------------+
    |         |            |
    v         v            v
  chat   structured     bind_tools
    |         |            |
    v         v            v
  text    CityInfo      tool_calls
```

## Why this matters for the agent

The assessment requires tool calling, structured output, and reliable prompts. This script
tests those three capabilities before they are mixed into the graph. If this fails, the agent
will fail, so it is the first check after changing models.
