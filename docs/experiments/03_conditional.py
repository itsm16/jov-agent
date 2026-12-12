"""Experiment 03: routing with a conditional edge and a real model decision.

The OpenAI-compatible model decides whether the request is clear. The graph then routes to
clarification or planning based on that structured decision.

Run:
    uv run --project server python docs/experiments/03_conditional.py
"""

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from llm import build_llm, get_model_name, is_llm_configured
from models import ClarityAssessment


class State(TypedDict, total=False):
    request: str
    role: str
    location: str
    needs_clarification: bool
    questions: list[str]
    plan: dict


def intake(state: State) -> dict:
    parts = [part.strip() for part in state["request"].split(",")]
    role = parts[0] if parts else ""
    location = parts[1] if len(parts) > 1 else ""
    return {"role": role, "location": location}


def assess(state: State) -> dict:
    fallback_clear = state["role"].lower() not in {"engineer", "developer", "manager"}
    fallback = {
        "needs_clarification": not fallback_clear,
        "questions": [] if fallback_clear else [
            f"Which kind of {state['role']} role do you mean?",
            f"Should {state['location']} be treated as a city, region, or state?",
        ],
    }

    if not is_llm_configured():
        print("NIM_KEY missing; using fallback clarity rule.")
        return fallback

    try:
        model = build_llm(max_tokens=256).with_structured_output(
            ClarityAssessment, method="function_calling"
        )
        result = model.invoke(
            [
                (
                    "system",
                    "You are a hiring intake classifier. Decide whether a role and location "
                    "are specific enough to search. Ask 1-3 short questions only when needed. "
                    "Broad titles like Engineer, Developer, or Manager are ambiguous. A city "
                    "like Bangalore is clear; a whole state like Texas may need a location scope.",
                ),
                (
                    "human",
                    f"Request: {state['request']}\n"
                    f"Role: {state['role']}\n"
                    f"Location: {state['location']}",
                ),
            ]
        )
        questions = [] if result.clear else result.questions[:3]
        return {"needs_clarification": not result.clear, "questions": questions}
    except Exception as exc:
        print(f"Model failed ({type(exc).__name__}: {exc}); using fallback clarity rule.")
        return fallback


def route_after_assess(state: State) -> str:
    return "clarify" if state["needs_clarification"] else "plan"


def clarify(state: State) -> dict:
    return {
        "questions": state["questions"],
        "plan": {"status": "waiting for answers"},
    }


def plan(state: State) -> dict:
    return {
        "plan": {
            "titles": [state["role"]],
            "location": state["location"],
            "status": "ready",
        }
    }


builder = StateGraph(State)
builder.add_node("intake", intake)
builder.add_node("assess", assess)
builder.add_node("clarify", clarify)
builder.add_node("plan", plan)
builder.add_edge(START, "intake")
builder.add_edge("intake", "assess")
builder.add_conditional_edges(
    "assess",
    route_after_assess,
    {"clarify": "clarify", "plan": "plan"},
)
builder.add_edge("clarify", END)
builder.add_edge("plan", END)

graph = builder.compile()


if __name__ == "__main__":
    print(f"Model: {get_model_name()}")
    for request in ["Data Analyst, Bangalore", "Manager, India"]:
        result = graph.invoke({"request": request})
        print(f"\n{request}")
        print(result)
