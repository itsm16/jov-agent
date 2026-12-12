# 04 — Human in the loop with a model decision

Program: [`../experiments/04_hitl.py`](../experiments/04_hitl.py)

## What it is really doing

| What we write | Simple meaning | Technical name | Why it helps the agent |
|---|---|---|---|
| `assess` node | We ask the model whether we must ask the user something | Model + structured `ClarityAssessment` | Avoids searching for a vague role |
| `add_node("clarify", clarify)` | We add a step that stops and waits for the user | Node containing `interrupt()` | The run can pause without losing its place |
| `interrupt({...})` | We hand the questions to the caller and freeze the run | Interrupt payload | The UI can render the questions as a form |
| `InMemorySaver()` | We give LangGraph a place to save the paused run | Checkpointer | The same thread can be found later |
| `thread_id` | We give this conversation a stable name | Config key | Resume targets the right paused run |
| `Command(resume=...)` | We hand the user's answers back to the frozen run | Resume command | The graph continues from the same point |
| `plan` node | We turn the answers into a search plan | Model + structured `SearchPlan` | Produces the next concrete step |

```text
                         -> clarify (interrupt) -> plan -> END
START -> intake -> assess
                         -> plan -> END
```

## The pause

```python
def clarify(state: State) -> dict:
    answer = interrupt({
        "kind": "clarification",
        "request": state["request"],
        "questions": state["questions"],
    })
    return {"answers": answer, "needs_clarification": False}
```

The model call happens in `assess`, before the pause. The `clarify` node only interrupts
and stores the answer. This matters because a resumed node re-runs from its first line.

## Resuming

```python
config = {"configurable": {"thread_id": "experiment-04-ambiguous"}}
result = graph.invoke({"request": "Engineer, Texas"}, config)

payload = result["__interrupt__"][0].value
result = graph.invoke(
    Command(resume={"role": "Software Engineer", "location": "Austin, Texas"}),
    config,
)
```

The resume value becomes the return value of `interrupt()`. The same `thread_id` is
required.

## The model calls

`assess` uses `ClarityAssessment`; `plan` uses `SearchPlan`. Both use
`with_structured_output(..., method="function_calling")` against the NVIDIA
OpenAI-compatible endpoint. If the key is missing or a call fails, both nodes fall back to
simple deterministic rules.

## What to observe

```bash
uv run --project server python server/docs/experiments/04_hitl.py
```

- The clear request goes straight to a model-generated plan.
- The ambiguous request prints the questions, auto-answers when stdin is not a terminal,
  resumes, and generates a plan from the answers.

## Graph

```text
+--------+
| START  |
+---+----+
    |
    v
+--------+
| intake |
+---+----+
    |
    v
+--------+
| assess |
+---+----+
    |
    +-- clear ----> plan (LLM) ----> END
    |
    +-- unclear --> clarify (interrupt)
                          |
                          v
                    waits for user
                          |
                          v
                    Command(resume)
                          |
                          v
                    plan (LLM) ----> END
```

A clear request skips `clarify` and goes straight from `assess` to `plan`.

## Why this matters for the agent

This is the core assessment requirement: pause at the right moment, ask 1–3 targeted
questions, and resume correctly on the same thread. The FastAPI layer will expose this over
HTTP, and the React client will render the interrupt payload as a form.
