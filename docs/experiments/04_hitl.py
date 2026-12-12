"""Experiment 04: human-in-the-loop with a real model decision.

The OpenAI-compatible model decides whether clarification is needed and later turns the
answers into a search plan. The graph pauses with interrupt() and resumes with
Command(resume=...) on the same checkpointed thread.

Run:
    uv run --project server python docs/experiments/04_hitl.py
"""

import sys

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from typing_extensions import TypedDict

from llm import build_llm, get_model_name, is_llm_configured
from models import ClarityAssessment, SearchPlan


class State(TypedDict, total=False):
    request: str
    role: str
    location: str
    needs_clarification: bool
    questions: list[str]
    answers: dict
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
    answer = interrupt(
        {
            "kind": "clarification",
            "request": state["request"],
            "questions": state["questions"],
        }
    )
    return {"answers": answer, "needs_clarification": False}


def plan(state: State) -> dict:
    answers = state.get("answers") or {}
    final_role = answers.get("role", state["role"])
    final_location = answers.get("location", state["location"])
    fallback = {
        "plan": {
            "titles": [final_role],
            "location": final_location,
            "status": "ready",
            "rationale": "Fallback plan built from the intake and clarification answers.",
        }
    }

    if not is_llm_configured():
        return fallback

    try:
        model = build_llm(max_tokens=384).with_structured_output(
            SearchPlan, method="function_calling"
        )
        result = model.invoke(
            [
                (
                    "system",
                    "Turn a hiring request and clarification answers into a small search plan. "
                    "Return 1-5 title variants, one location, and a one-line rationale.",
                ),
                (
                    "human",
                    f"Original request: {state['request']}\n"
                    f"Initial role: {state['role']}\n"
                    f"Initial location: {state['location']}\n"
                    f"Answers: {answers}",
                ),
            ]
        )
        return {
            "plan": {
                **result.model_dump(),
                "status": "ready",
            }
        }
    except Exception as exc:
        print(f"Plan model failed ({type(exc).__name__}: {exc}); using fallback plan.")
        return fallback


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
builder.add_edge("clarify", "plan")
builder.add_edge("plan", END)

checkpointer = InMemorySaver()
graph = builder.compile(checkpointer=checkpointer)


def ask_user(payload: dict) -> dict:
    print("\nAgent asks:")
    for question in payload["questions"]:
        print(f"  - {question}")

    if not sys.stdin.isatty():
        answer = {"role": "Software Engineer", "location": "Austin, Texas"}
        print(f"\nNon-interactive run, using: {answer}")
        return answer

    role = input("Role: ").strip() or "Software Engineer"
    location = input("Location: ").strip() or "Austin, Texas"
    return {"role": role, "location": location}


def run(request: str, thread_id: str) -> dict:
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke({"request": request}, config)

    interrupt_data = result.get("__interrupt__")
    if interrupt_data:
        payload = interrupt_data[0].value
        print(f"\nPaused for: {payload['request']}")
        result = graph.invoke(Command(resume=ask_user(payload)), config)

    return result


if __name__ == "__main__":
    print(f"Model: {get_model_name()}")

    print("\nClear request:")
    print(run("Data Analyst, Bangalore", "experiment-04-clear"))

    print("\nAmbiguous request:")
    print(run("Engineer, Texas", "experiment-04-ambiguous"))
