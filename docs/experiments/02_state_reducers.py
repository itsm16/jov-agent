"""Experiment 02: typed state and reducers.

A reducer decides how a field is updated when multiple nodes return it.
Without a reducer, the newest value wins. With operator.add, list values merge.

Run:
    uv run python experiments/02_state_reducers.py
"""

import operator
from typing import Annotated

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict


class State(TypedDict, total=False):
    request: str
    steps: Annotated[list[str], operator.add]
    current: str


def intake(state: State) -> dict:
    return {"steps": ["intake"], "current": "intake"}


def enrich(state: State) -> dict:
    return {"steps": ["enrich"], "current": "enrich"}


def finish(state: State) -> dict:
    return {"steps": ["finish"], "current": "finish"}


builder = StateGraph(State)
builder.add_node("intake", intake)
builder.add_node("enrich", enrich)
builder.add_node("finish", finish)
builder.add_edge(START, "intake")
builder.add_edge("intake", "enrich")
builder.add_edge("enrich", "finish")
builder.add_edge("finish", END)

graph = builder.compile()


if __name__ == "__main__":
    result = graph.invoke({"request": "Data Analyst, Bangalore", "steps": []})
    print(result)
    print("steps merged:", " -> ".join(result["steps"]))



# - graph 
# start -> intake -> enrich -> finish -> END

# now this is a new one in previous i only saw how node runs a function
#  here i see that steps a state somehow auto appended that wasn't mentioned
#  or due to my ocassional python
#  but a guess is
# in each intake enrick these strings that are passed
# are appended in an array /list

# my confusion is i don't see list being.append or etc
# so i think steps Annotated is given this string and it adds to the list beside

# or another close guess is steps: ["finish etc."] actually runs op.add and adds given string to list
