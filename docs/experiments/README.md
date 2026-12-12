# LangGraph experiments

Small standalone scripts for learning the pieces before wiring the real agent.

Run from the repository root:

```bash
uv run --project server python server/docs/experiments/01_state_graph.py
uv run --project server python server/docs/experiments/02_state_reducers.py
uv run --project server python server/docs/experiments/03_conditional.py
uv run --project server python server/docs/experiments/04_hitl.py
uv run --project server python server/docs/experiments/05_openai_basics.py
uv run --project server python server/docs/experiments/06_openai_raw.py
```

| File | Teaches | Write-up |
|---|---|---|
| `01_state_graph.py` | State, nodes, edges, START/END | [`../program-docs/01_state_graph.md`](../program-docs/01_state_graph.md) |
| `02_state_reducers.py` | Typed state and reducer merging | [`../program-docs/02_state_reducers.md`](../program-docs/02_state_reducers.md) |
| `03_conditional.py` | Model decision and conditional routing | [`../program-docs/03_conditional.md`](../program-docs/03_conditional.md) |
| `04_hitl.py` | `interrupt()`, `Command(resume=...)`, checkpointer | [`../program-docs/04_hitl.md`](../program-docs/04_hitl.md) |
| `05_openai_basics.py` | Chat, structured output, tool calling | [`../program-docs/05_openai_basics.md`](../program-docs/05_openai_basics.md) |
| `06_openai_raw.py` | Raw OpenAI Python SDK | [`../program-docs/06_openai_raw.md`](../program-docs/06_openai_raw.md) |

Experiments 03–06 use the OpenAI-compatible NVIDIA NIM endpoint configured in `server/.env`.
Experiment 04 auto-answers when stdin is not a terminal, so it can run from scripts and CI.
