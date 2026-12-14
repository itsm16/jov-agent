import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from langgraph.types import Command

from agent.adzuna import jobs_source
from agent.graph import build_graph
from agent.llm import get_model_name, is_llm_configured
from agent.render import compose_postings_brief
from cli.log import RunLog


def _ask_clarification(payload: dict, log: RunLog) -> dict:
    questions = payload.get("questions") or [
        "What role and location should I search?"
    ]
    log.echo("\nAgent needs clarification:")
    for index, question in enumerate(questions, start=1):
        log.echo(f"  {index}. {question}")

    if not sys.stdin.isatty():
        message = "Non-interactive run: using best judgment for the missing details."
        log.echo(message)
        log.event("clarification_auto_answer", {"reason": message})
        return {"note": "No interactive input available; use best judgment."}

    answers: dict[str, str] = {}
    for question in questions:
        answer = input(f"  > {question}\n    ").strip() or "No preference"
        answers[question] = answer
        log.write(f"  > {question}\n    {answer}")
    log.event("clarification_answers", answers)
    return answers


def _ask_approval(payload: dict, log: RunLog) -> dict:
    plan = payload.get("plan", {})
    log.echo("\nProposed search plan:")
    log.echo(f"  Titles: {', '.join(plan.get('titles', [])) or 'none'}")
    log.echo(f"  Location: {plan.get('location', 'not set')}")
    log.echo(f"  Country: {plan.get('country', 'not set')}")
    log.echo(f"  Max age: {plan.get('max_days_old', 'not set')} days")
    log.echo(f"  Results per search: {plan.get('results_per_page', 'not set')}")
    log.echo(f"  Why: {plan.get('rationale', 'no rationale')}")
    log.json_block("PLAN", plan)

    if not sys.stdin.isatty():
        message = "Non-interactive run: approving the plan."
        log.echo(message)
        log.event("plan_auto_approved", {"reason": message})
        return {"approved": True, "feedback": "Auto-approved."}

    choice = input("\nApprove this plan? [Y/n] ").strip().lower()
    log.write(f"\nApprove this plan? [Y/n] {choice}")
    if choice in {"", "y", "yes"}:
        log.event("plan_approval", {"approved": True, "feedback": ""})
        return {"approved": True, "feedback": ""}

    feedback = input("What should change? ").strip()
    log.write(f"What should change? {feedback}")
    decision = {
        "approved": False,
        "feedback": feedback or "Please revise the plan.",
    }
    log.event("plan_approval", decision)
    return decision


def run_once(
    graph,
    *,
    request: str,
    user_id: str,
    thread_id: str,
    auto_approve: bool,
    target_postings: int,
    log: RunLog,
) -> dict:
    config = {"configurable": {"thread_id": thread_id}}
    log.event(
        "run_start",
        {
            "request": request,
            "user_id": user_id,
            "thread_id": thread_id,
            "auto_approve": auto_approve,
            "target_postings": target_postings,
        },
    )
    result = graph.invoke(
        {
            "request": request,
            "user_id": user_id,
            "auto_approve": auto_approve,
            "target_postings": target_postings,
            "clarification_rounds": 0,
            "approval_rounds": 0,
            "broaden_rounds": 0,
            "status": "starting",
        },
        config,
    )

    while True:
        interrupts = result.get("__interrupt__")
        if not interrupts:
            break
        payload = interrupts[0].value
        log.event("interrupt", payload)
        kind = payload.get("kind")
        if kind == "clarification":
            answer = _ask_clarification(payload, log)
        elif kind == "plan_approval":
            answer = _ask_approval(payload, log)
        else:
            log.echo(f"Unknown interrupt: {payload}")
            break
        log.event("resume", answer)
        result = graph.invoke(Command(resume=answer), config)

    return result


def _print_result(result: dict, log: RunLog) -> None:
    postings = result.get("postings", [])
    brief_markdown = result.get("brief_markdown", "No brief was produced.")
    log.echo("\n" + compose_postings_brief(postings, brief_markdown).rstrip())

    notes = result.get("run_notes", [])
    if notes:
        log.echo("\nRun notes:")
        for note in notes:
            log.echo(f"  - {note}")

    errors = result.get("errors", [])
    if errors:
        log.echo("\nErrors:")
        for error in errors:
            log.echo(f"  - {error}")

    attempts = result.get("attempts", [])
    stats = {
        "tool_calls": len(attempts),
        "unique_postings": len(postings),
        "broaden_rounds": result.get("broaden_rounds", 0),
    }
    log.echo(
        "\nStats: "
        f"{stats['tool_calls']} tool call(s), "
        f"{stats['unique_postings']} unique posting(s), "
        f"{stats['broaden_rounds']} broaden round(s)."
    )
    log.json_block("ATTEMPTS", attempts)
    log.json_block("BRIEF JSON", result.get("brief", {}))
    log.event(
        "run_finished",
        {
            "status": result.get("status"),
            "stats": stats,
            "errors": errors,
            "run_notes": notes,
        },
    )


def _save_run_artifacts(
    directory: str,
    *,
    request: str,
    result: dict,
    thread_id: str,
    target_postings: int,
    auto_approve: bool,
    log: RunLog,
) -> None:
    root = Path(directory).expanduser()
    try:
        root.mkdir(parents=True, exist_ok=True)
        answers = result.get("answers", {})
        clarity_questions = result.get("clarity", {}).get("questions", [])
        if clarity_questions:
            questions = [
                {
                    "question": question,
                    "answer": answers.get(question, ""),
                }
                for question in clarity_questions
            ]
        else:
            questions = [
                {"question": question, "answer": answer}
                for question, answer in answers.items()
            ]
        attempts = result.get("attempts", [])
        postings = result.get("postings", [])
        meta = {
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "request": request,
            "thread_id": thread_id,
            "model": get_model_name(),
            "jobs_source": jobs_source(),
            "target_postings": target_postings,
            "auto_approve": auto_approve,
            "stats": {
                "tool_calls": len(attempts),
                "unique_postings": len(postings),
                "broaden_rounds": result.get("broaden_rounds", 0),
            },
            "run_notes": result.get("run_notes", []),
            "errors": result.get("errors", []),
        }
        (root / "request.txt").write_text(request + "\n", encoding="utf-8")
        (root / "questions.json").write_text(
            json.dumps(
                {"request": request, "questions": questions},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        for name, payload in (
            ("plan.json", result.get("plan", {})),
            ("brief.json", result.get("brief", {})),
            ("postings.json", postings),
            ("meta.json", meta),
        ):
            (root / name).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        (root / "brief.md").write_text(
            compose_postings_brief(
                postings,
                result.get("brief_markdown", ""),
            ),
            encoding="utf-8",
        )
        log.echo(f"Saved sample run to {root}")
        log.event("sample_saved", {"directory": str(root)})
    except OSError as exc:
        log.echo(f"Warning: could not save sample run to {root}: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Talent Market Scout agent from the command line."
    )
    parser.add_argument("--request", default="", help="Role and location to search.")
    parser.add_argument("--user", default="demo", help="Preference Store user id.")
    parser.add_argument("--thread-id", default="", help="Checkpoint thread id.")
    parser.add_argument(
        "--postings",
        type=int,
        default=20,
        help="Target postings to fetch (1-200). 200 uses four Adzuna calls.",
    )
    parser.add_argument(
        "--log-file",
        default="",
        help="Optional path for an appended, secret-redacted run log.",
    )
    parser.add_argument(
        "--save-run",
        default="",
        help="Optional directory for request, questions, plan, brief, and meta files.",
    )
    parser.add_argument(
        "--no-approve",
        action="store_true",
        help="Skip the plan approval interrupt.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Exit after one search instead of asking for another.",
    )
    args = parser.parse_args()
    if not 1 <= args.postings <= 200:
        parser.error("--postings must be between 1 and 200")

    log = RunLog(args.log_file or None)
    try:
        log.echo(f"Model: {get_model_name()}")
        if not is_llm_configured():
            log.echo("NIM_KEY is missing; the CLI will use deterministic fallbacks.")
        if log.enabled:
            log.echo(f"Logging to {log.path}")
        log.event(
            "run_config",
            {
                "model": get_model_name(),
                "jobs_source": jobs_source(),
                "target_postings": args.postings,
                "auto_approve": args.no_approve or not sys.stdin.isatty(),
                "thread_id": args.thread_id,
                "user_id": args.user,
            },
        )
        if args.postings > 50:
            pages = (args.postings + 49) // 50
            log.echo(
                f"Posting target: {args.postings}; "
                f"fetching up to {pages} page(s) of 50."
            )

        graph = build_graph()
        request = args.request.strip()
        if not request:
            request = input("Search request (role, location): ").strip()
            log.write(f"Search request (role, location): {request}")

        while True:
            if not request:
                log.echo("No request supplied.")
                break
            thread_id = args.thread_id or f"cli-{args.user}-{uuid.uuid4().hex[:8]}"
            result = run_once(
                graph,
                request=request,
                user_id=args.user,
                thread_id=thread_id,
                auto_approve=args.no_approve or not sys.stdin.isatty(),
                target_postings=args.postings,
                log=log,
            )
            _print_result(result, log)
            if args.save_run:
                _save_run_artifacts(
                    args.save_run,
                    request=request,
                    result=result,
                    thread_id=thread_id,
                    target_postings=args.postings,
                    auto_approve=args.no_approve or not sys.stdin.isatty(),
                    log=log,
                )
            log.event("search_complete", {"request": request, "thread_id": thread_id})

            if args.once or not sys.stdin.isatty():
                break
            again = input(
                "\nRun another search with the saved preferences? [y/N] "
            ).strip().lower()
            log.write(
                "\nRun another search with the saved preferences? [y/N] "
                f"{again}"
            )
            if again not in {"y", "yes"}:
                break
            request = input("Search request (role, location): ").strip()
            log.write(f"Search request (role, location): {request}")
            args.thread_id = ""
    finally:
        log.close()


if __name__ == "__main__":
    main()
