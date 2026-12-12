# 06 — Raw OpenAI SDK

Program: [`../experiments/06_openai_raw.py`](../experiments/06_openai_raw.py)

## What it is really doing

| What we write | Simple meaning | Technical name | Why it helps the agent |
|---|---|---|---|
| `OpenAI(...)` | We open the raw client with the key and endpoint | OpenAI SDK client | Shows the transport layer without LangChain |
| `chat.completions.create(...)` | We send one message and ask for one answer | HTTP call to `/v1/chat/completions` | Confirms NVIDIA supports the OpenAI protocol |
| `response.choices[0].message` | We read the answer from the response object | Completion response | Shows the wire format LangChain wraps |

```python
client = OpenAI(api_key=get_api_key(), base_url=get_base_url())
response = client.chat.completions.create(
    model=get_model_name(),
    messages=[{"role": "user", "content": "hey there"}],
)
```

## What to observe

```bash
uv run --project server python server/docs/experiments/06_openai_raw.py
```

You should get a short greeting. If this fails, the key, base URL, or model name is wrong,
regardless of LangGraph.

## Graph

```text
+-------------------+
| Python experiment |
+--------+----------+
         |
         v
+-------------------+
| OpenAI client     |
+--------+----------+
         |
         v
+------------------------------+
| NVIDIA OpenAI-compatible API |
+--------+---------------------+
         |
         v
+------------------------------+
| chat.completions.create(...) |
+--------+---------------------+
         |
         v
+------------------------------+
| response.choices[0].message  |
+------------------------------+
```

## Why this matters for the agent

It separates transport from orchestration. When a LangChain or LangGraph call fails, this
script tells us whether the model endpoint itself is healthy. It is the Python version of the
raw JavaScript OpenAI example.
