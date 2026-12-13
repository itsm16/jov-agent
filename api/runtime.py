from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from agent.graph import build_graph

_checkpointer = InMemorySaver()
_store = InMemoryStore()
_graph = build_graph(checkpointer=_checkpointer, store=_store)


def get_graph():
    return _graph
