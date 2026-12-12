# 02 — State reducers

Program: [`../experiments/02_state_reducers.py`](../experiments/02_state_reducers.py)

## What it is really doing

| What we write | Simple meaning | Technical name | Why it helps the agent |
|---|---|---|---|
| `Annotated[list[str], operator.add]` | We tell LangGraph to append list items instead of replacing the list | Reducer on a state field | Retries and parallel batches can add evidence without losing earlier evidence |
| `steps: []` in the input | We start with an empty list so there is something to append to | Initial state value | Gives the reducer a base |
| `return {"steps": ["intake"]}` | This node adds one item to the shared list | Partial state update | Each step contributes its own trace |
| `current` without a reducer | This field keeps only the newest value | Default last-write-wins update | Good for status, stage, or the latest message |
| Three nodes in a row | Each step adds its item and passes the state on | Sequential graph | Shows exactly how merging works |

This experiment does not call OpenAI. It isolates state merging so the reducer behaviour is
easy to see.

## State

```python
class State(TypedDict, total=False):
    request: str
    steps: Annotated[list[str], operator.add]
    current: str
```

- `steps` appends because of the reducer.
- `current` replaces because it has no reducer.

## Nodes

```python
def intake(state: State) -> dict:
    return {"steps": ["intake"], "current": "intake"}

def enrich(state: State) -> dict:
    return {"steps": ["enrich"], "current": "enrich"}

def finish(state: State) -> dict:
    return {"steps": ["finish"], "current": "finish"}
```

## What to observe

```bash
uv run --project server python server/docs/experiments/02_state_reducers.py
```

```text
{'steps': ['intake', 'enrich', 'finish'], 'current': 'finish'}
steps merged: intake -> enrich -> finish
```

`current` holds only the last value. `steps` holds every contribution.

## Why this matters for the agent

The real graph needs reducers for postings fetched across retries, errors recorded by
different nodes, and analysis results returned by parallel `Send` branches. Without a
reducer, later writes would silently erase earlier work.

## Graph

```text
+-------+
| START |
+---+---+
    |
    v
+---------+       steps: [] + ["intake"]
| intake  |  -->  steps: ["intake"]
+----+----+
     |
     v
+---------+       steps: ["intake"] + ["enrich"]
| enrich  |  -->  steps: ["intake", "enrich"]
+----+----+
     |
     v
+---------+       steps: ["intake", "enrich"] + ["finish"]
| finish  |  -->  steps: ["intake", "enrich", "finish"]
+----+----+
     |
     v
   +-----+
   | END |
   +-----+
```

## Deeper explanation: partial updates, `Annotated`, and `operator.add`

There are two different things a node can do with state: mutate it directly, or return a
partial update.

### Direct mutation

```python
def intake(state):
    state["steps"].append("intake")
    return {"steps": state["steps"]}
```

`.append()` changes the existing list object in place and returns `None`. It works in a
simple sequential run, but it bypasses LangGraph's update model:

- parallel branches can overwrite each other
- replaying a node can mutate the list twice
- checkpointing works with updates, not hidden in-place changes
- the graph cannot apply a deterministic merge rule to something already mutated

### Partial update

```python
def intake(state):
    return {"steps": ["intake"]}
```

This returns a new list. It does not touch the current state.

LangGraph then applies the reducer for `steps`:

```python
state["steps"] = operator.add(state["steps"], ["intake"])
# same as: state["steps"] + ["intake"]
```

Only the value under the `steps` key is passed to the reducer. The rest of the returned
dict is handled separately.

### What `Annotated` means in Python

```python
from typing import Annotated
import operator

Steps = Annotated[list[str], operator.add]

print(Steps.__origin__)    # list[str]
print(Steps.__metadata__)  # (<built-in function add>,)
```

`Annotated` attaches metadata to a type. It does not execute anything.

- Real type: `list[str]`
- Metadata: `operator.add`
- `operator.add` is a plain function: `operator.add(a, b)` returns `a + b`
- For lists, `a + b` creates a new list

`Annotated` itself does nothing. LangGraph reads the annotation, finds `operator.add`, and
uses it as the merge function for the `steps` channel.

### What LangGraph does after a node returns

Conceptually:

```python
for key, value in node_return.items():
    if key in reducers:
        state[key] = reducers[key](state[key], value)
    else:
        state[key] = value
```

For this state:

```python
reducers = {"steps": operator.add}
```

and this node return:

```python
{"steps": ["intake"], "current": "intake"}
```

LangGraph does:

```python
state["steps"] = operator.add(state["steps"], ["intake"])
state["current"] = "intake"
```

`steps` is merged because it has a reducer. `current` is replaced because it does not.

### Full sequence

| Step | Node returns | Merged `steps` | `current` |
|---|---|---|---|
| start | — | `[]` | missing |
| `intake` | `{"steps": ["intake"]}` | `[] + ["intake"]` → `["intake"]` | `"intake"` |
| `enrich` | `{"steps": ["enrich"]}` | `["intake"] + ["enrich"]` | `"enrich"` |
| `finish` | `{"steps": ["finish"]}` | `["intake", "enrich"] + ["finish"]` | `"finish"` |

So the node says **what it contributes**, and the reducer says **how contributions
combine**. The node does not append; LangGraph creates the new merged list after the node
returns.
