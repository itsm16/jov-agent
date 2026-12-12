"""Experiment 01: the smallest useful LangGraph.

Run:
    uv run python experiments/01_state_graph.py
"""

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict


class State(TypedDict, total=False):
    request: str
    role: str
    reply: str


def intake(state: State) -> dict:
    role = state["request"].split(",")[0].strip()
    return {"role": role}


def respond(state: State) -> dict:
    return {"reply": f"Searching for {state['role']} roles."}


builder = StateGraph(State)
builder.add_node("intake", intake)
builder.add_node("respond", respond)
builder.add_edge(START, "intake")
builder.add_edge("intake", "respond")
builder.add_edge("respond", END)

graph = builder.compile()


if __name__ == "__main__":
    result = graph.invoke({"request": "Data Analyst, Bangalore"})
    print(result)



# -----------

# - graph
# declare nodes (functions only, that perform)
# give an order with .add_edge
# compile() in a var (graph) 
# now you can do graph.invoke(pass args that'll basically be state)

# - code
# - .node for nodes (executes functions has access to state)
# - .edge gives order and what node must be done executing for next to start 

# nothing to do with ai here