# 03 — Conditional routing with a model decision

Program: [`../experiments/03_conditional.py`](../experiments/03_conditional.py)

## What it is really doing

| What we write | Simple meaning | Technical name | Why it helps the agent |
|---|---|---|---|
| `add_node("assess", assess)` | We add a step that asks the model whether the request is clear | Model-backed node | Gives the graph a real judgement instead of a hard-coded rule |
| `ClarityAssessment` | We tell the model the exact shape of the answer we want | Pydantic + `with_structured_output` | We get `clear` and questions, not free text |
| `route_after_assess` | We read the decision and choose the next step | Routing function | The graph, not the prompt, decides where to go |
| `add_conditional_edges(...)` | We connect one step to two possible next steps | Conditional edge + path map | Makes clarify-or-plan visible and testable |
| `add_node("clarify", clarify)` | We add a branch that returns questions | Node | Handles the vague-request case |
| `add_node("plan", plan)` | We add a branch that returns a search plan | Node | Handles the clear-request case |

```text
                         -> clarify -> END
START -> intake -> assess
                         -> plan -> END
```

## The model call

The experiment uses `langchain-openai`'s `ChatOpenAI`, which talks to NVIDIA's
OpenAI-compatible endpoint. It is still the OpenAI chat-completions protocol.

```python
model = build_llm(max_tokens=256).with_structured_output(
    ClarityAssessment, method="function_calling"
)
result = model.invoke([...])
```

Configuration comes from `server/.env`:

```text
NIM_KEY=...
NIM_BASE_URL=https://integrate.api.nvidia.com/v1
NIM_MODEL=nvidia/nemotron-3.5-bolt-e4b
```

If the key is missing or the call fails, the program falls back to a simple rule: broad
roles such as Engineer, Developer, and Manager need clarification.

## What to observe

```bash
uv run --project server python server/docs/experiments/03_conditional.py
```

- `Data Analyst, Bangalore` is clear and goes to `plan`.
- `Engineer, Texas` is unclear and returns 1–3 questions.

## Graph

```text
+-------+
| START |
+---+---+
    |
    v
+--------+
| intake |
+---+----+
    |
    v
+--------+        +---------------------------+
| assess | <----> | LLM: ClarityAssessment    |
+---+----+        | clear / not clear         |
    |             +---------------------------+
    |
    +---------------------+
    |                     |
    v                     v
+---------+          +---------+
| clarify |          |  plan   |
+----+----+          +----+----+
     |                    |
     +---------+----------+
               |
               v
             +-----+
             | END |
             +-----+
```

## Why this matters for the agent

The real agent needs exactly this decision: pause only when the request is genuinely
ambiguous. Putting the routing in the graph keeps the prompt focused and the behaviour
testable.
