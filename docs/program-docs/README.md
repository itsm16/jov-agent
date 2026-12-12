# Program docs

One explanation per runnable experiment. The code lives in [`../experiments/`](../experiments/).

| Program | Explanation | Focus |
|---|---|---|
| `01_state_graph.py` | [`01_state_graph.md`](./01_state_graph.md) | Graph, state, nodes, edges |
| `02_state_reducers.py` | [`02_state_reducers.md`](./02_state_reducers.md) | Typed state and reducers |
| `03_conditional.py` | [`03_conditional.md`](./03_conditional.md) | Model decision and conditional routing |
| `04_hitl.py` | [`04_hitl.md`](./04_hitl.md) | Human-in-the-loop pause and resume |
| `05_openai_basics.py` | [`05_openai_basics.md`](./05_openai_basics.md) | Chat, structured output, tools |
| `06_openai_raw.py` | [`06_openai_raw.md`](./06_openai_raw.md) | Raw OpenAI SDK |

Run a program from the repository root:

```bash
uv run --project server python server/docs/experiments/01_state_graph.py
```

The assembled agent that joins these ideas is documented in [`../plan/`](../plan/).
