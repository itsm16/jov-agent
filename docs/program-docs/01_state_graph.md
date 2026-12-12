# 01 — State graph

Program: [`../experiments/01_state_graph.py`](../experiments/01_state_graph.py)

## What it is really doing

| What we write | Simple meaning | Technical name | Why it helps the agent |
|---|---|---|---|
| `State` | We decide which facts the agent carries from step to step | `TypedDict` state schema | Every step reads and writes the same facts |
| `add_node("intake", intake)` | We add a step called intake that runs the intake function | Register a node | Separates one job from the others |
| `add_node("respond", respond)` | We add a second step that writes the answer | Register a node | Keeps formatting separate from parsing |
| `add_edge(START, "intake")` | We say the run begins at intake | Directed edge from the start node | Makes the entry point explicit |
| `add_edge("intake", "respond")` | We say intake must finish before respond runs | Directed edge | Guarantees the order of work |
| `add_edge("respond", END)` | We say the run stops after respond | Edge to the end node | Gives the run a clear finish |
| `compile()` | We turn the blueprint into something we can run | Build a `CompiledStateGraph` | Produces the object we invoke |

```text
START -> intake -> respond -> END
```

This experiment does not call OpenAI. It isolates graph building so model failures cannot
hide wiring problems.

## State

```python
class State(TypedDict, total=False):
    request: str
    role: str
    reply: str
```

`total=False` lets the initial input provide only `request`. LangGraph passes the current
state into each node and merges the returned dictionary into it.

## Nodes

`intake` extracts the role. `respond` reads the role that `intake` added.

```python
def intake(state: State) -> dict:
    return {"role": state["request"].split(",")[0].strip()}

def respond(state: State) -> dict:
    return {"reply": f"Searching for {state['role']} roles."}
```

A node does not have to return the whole state. Returning partial updates is normal.

## What to observe

```bash
uv run --project server python server/docs/experiments/01_state_graph.py
```

Output:

```text
{'request': 'Data Analyst, Bangalore', 'role': 'Data Analyst', 'reply': 'Searching for Data Analyst roles.'}
```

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
+---------+
| respond |
+----+----+
     |
     v
   +-----+
   | END |
   +-----+
```

## Why this matters for the agent

Every later feature uses this shape: intake adds normalized fields, planning adds a search
plan, fetching adds postings, analysis adds findings, and the brief node adds the final
output.
