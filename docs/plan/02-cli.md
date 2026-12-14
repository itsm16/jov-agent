# CLI surface

Status: implemented in `server/cli/main.py`.

The CLI is the first runnable surface for the assembled agent. It starts a run, handles
interrupts in the terminal, resumes the same thread, prints the final brief, and keeps
the process alive so the in-memory Store can carry preferences into the next run.

Shared behaviour is in [`01-shared-agent.md`](./01-shared-agent.md). This file only
describes what is different for the CLI.

## Files

```text
server/cli/
  __init__.py
  main.py       argument parsing, interrupt prompts, resume loop, output
```

## Run

From the repository root:

```bash
uv run --directory server python -m cli.main
```

With a request:

```bash
uv run --directory server python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --once
```

From inside `server/`:

```bash
uv run python -m cli.main --request "Engineer, Austin, TX" --once
```

## Flags

| Flag | Meaning |
|---|---|
| `--request "role, location"` | Start without the request prompt |
| `--user demo` | Preference Store namespace |
| `--thread-id "id"` | Reuse a checkpoint thread |
| `--no-approve` | Skip the plan approval interrupt |
| `--once` | Exit after one search |

If stdin is not a terminal, the CLI:

- answers clarification with “use best judgment”
- approves the plan automatically

That makes it usable from scripts and smoke tests.

## Run and resume loop

The CLI does not use a second graph. It uses one compiled graph with one
`InMemorySaver` and one `InMemoryStore`.

```text
build graph once
      |
      v
graph.invoke(initial state, thread_id)
      |
      v
__interrupt__ present?
      |
      +-- no --> print brief --> maybe another run
      |
      +-- yes --> read payload kind
                    |
                    +-- clarification --> ask questions
                    |
                    +-- plan_approval --> approve or reject
                              |
                              v
                    graph.invoke(Command(resume=answer), same thread_id)
                              |
                              +--> repeat until no interrupt
```

### Clarification interrupt

Payload:

```json
{
  "kind": "clarification",
  "request": "Engineer, Texas",
  "questions": ["Which kind of Engineer role do you mean?"]
}
```

Resume value:

```json
{
  "Which kind of Engineer role do you mean?": "Software Engineer",
  "Which city in Texas?": "Austin"
}
```

The node merges these answers into `state["answers"]` and increments
`clarification_rounds`. The graph then re-runs `assess_clarity`.

### Plan approval interrupt

Payload:

```json
{
  "kind": "plan_approval",
  "plan": {
    "titles": ["Data Analyst"],
    "location": "Bangalore",
    "country": "in",
    "max_days_old": 30,
    "results_per_page": 20,
    "rationale": "..."
  }
}
```

Resume value:

```json
{
  "approved": false,
  "feedback": "Use a wider date window"
}
```

A rejected plan goes back to `plan_search` with the feedback. After two approval
attempts, the graph proceeds so the run cannot loop forever.

## After approval: fetch, output, and thread

Approval does not start a new run. The CLI resumes the same `thread_id`; the graph
continues at `fetch_postings`.

1. The model chooses `search_jobs` arguments; Python executes the tool. If the model
   fails or returns no tool call, Python calls the tool deterministically.
2. Python paginates toward the target, validates rows with `JobPosting`, deduplicates
   them, and keeps the target count. `--postings` controls the target (default 20,
   capped at 200).
3. The CLI prints every kept posting, then the narrative brief, using
   `compose_postings_brief`.
4. `write_brief` sends the deterministic analysis and a compact top-8 evidence subset
   to the model. The full posting list is rendered from state, not by the model.
5. The CLI keeps the graph and thread alive for the next interrupt or search.

## Store demonstration

The CLI builds the graph once and keeps it alive between searches:

```text
first run  -> finalize saves preferences
              |
              v
Run another search? [y/N]
              |
              v
second run -> intake loads preferences from Store
```

The second run should print:

```text
Loaded saved preferences from Store.
```

Because this is `InMemoryStore`, the memory disappears when the CLI exits. That is
acceptable for the local demo and matches the chosen first-phase scope.

## Output

The CLI prints:

1. Every fetched posting as a Markdown table from `render_postings`.
2. The narrative brief from `state["brief_markdown"]`.
3. Run notes, including clarity, plan, tool calls, analysis, brief, and Store writes.
4. Errors, if any.
5. Stats: tool calls, unique postings, broaden rounds.

The postings table and narrative brief are separated by `---`. The API returns the
same posting list through `result.postings` and the same narrative through
`result.brief_markdown`.

## What is different from the API

| Concern | CLI | API |
|---|---|---|
| Start a run | `graph.invoke` directly | `POST /api/runs` |
| Present questions | `input()` prompts | Interrupt JSON response |
| Present plan | Printed plan | Approval interrupt JSON |
| Resume | `Command(resume=...)` in a loop | `POST /api/runs/{thread_id}/resume` |
| Transport | Terminal text | JSON responses |
| Process lifetime | One CLI process | One API process for in-memory state |
| Memory | Process-local `InMemorySaver` and `InMemoryStore` | Same, so a restart loses threads and preferences |
| Errors | Printed after the run | HTTP status plus error body |

## Smoke tests

```bash
uv run --directory server python -m cli.main \
  --request "Data Analyst, Bangalore" --once
```

Expected: one tool call, unique postings, a brief, and a saved-preferences note.

```bash
uv run --directory server python -m cli.main \
  --request "Astronaut, Bangalore" --once
```

Expected: bounded broaden rounds, a low-confidence brief, and no crash.

```bash
uv run --directory server python -m cli.main \
  --request "Engineer, Texas" --once
```

Expected: clarification interrupt, automatic non-interactive answer, USD salary band,
and a brief.

## Limitations

- `InMemorySaver` loses paused runs on exit.
- `InMemoryStore` loses preferences on exit.
- The CLI expects an OpenAI-compatible NIM endpoint for model-backed steps.
- The jobs data is still fake until Adzuna credentials are available.
