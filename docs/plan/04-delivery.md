# Delivery plan

This file maps the assessment requirements to the current build and the remaining work.

## Evaluation mapping

| Requirement | Current evidence | Remaining work |
|---|---|---|
| Explicit graph with state, nodes, routing | `server/agent/graph.py`, `state.py`, `nodes.py`; experiments 01–04 | None for the CLI; API reuses it |
| Human-in-the-loop pause and resume | `clarify` and `approve_plan` use `interrupt()`; CLI resumes with `Command` | HTTP resume endpoint and UI |
| Tool calling against a real jobs API | Model-bound fake `search_jobs` with Adzuna-shaped arguments; fallback and dedupe | Add Adzuna `@tool` behind the same signature |
| Reliable prompts and structured output | Pydantic clarity, plan, and brief; fallback model; deterministic fallbacks | Add tests for malformed output and API errors |
| Graceful handling of messy data and failures | Missing/predicted salaries, duplicates, invalid postings, bounded broaden loop, errors reducer | Adzuna rate limits, timeouts, and HTML cleanup |
| Explain decisions in writing and live | Experiments plus plan docs; graph is small and traceable | Final write-up and live demo script |

Pydantic is not a substitute for correctness. It validates shape. The graph still needs
explicit prompts, fallbacks, evidence-ID checks, and deterministic salary/demand values.

## Phase status

| Phase | Status |
|---|---|
| 1. Shared agent + CLI with fake jobs | Done |
| 2. Real Adzuna tool | Next |
| 3. FastAPI run/resume endpoints | Planned |
| 4. Next.js request, clarification, approval, brief UI | Planned |
| 5. Tests, samples, write-up, demo | Planned |

## Phase 2: Adzuna

Keep the existing tool contract:

```text
search_jobs(what, where, country, max_days_old, results_per_page, page)
```

Implementation notes:

- Read `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` from `server/.env`.
- Call `https://api.adzuna.com/v1/api/jobs/{country}/search/{page}`.
- Map Adzuna fields into `JobPosting`.
- Strip HTML from descriptions.
- Handle `429`, timeout, and non-JSON responses.
- Keep the fake tool selectable with an env flag for tests and offline demos.
- Add an `adzuna_configured` flag to `/api/health`.

## Phase 3: API

Add the endpoints described in [`03-api.md`](./03-api.md):

1. `POST /api/runs`
2. `POST /api/runs/{thread_id}/resume`
3. `GET /api/runs/{thread_id}`
4. `GET /api/health`
5. Optional SSE stream

The API must compile the graph once and keep the same saver and Store for the process
lifetime.

## Phase 4: UI

The smallest useful screen has four states:

1. Request form.
2. Clarification questions with answers.
3. Plan approval with approve/reject and feedback.
4. Brief with Markdown, snapshot, top postings, and caveats.

The UI should call the API, not import Python code.

## Phase 5: Deliverables

- Two sample runs:
  - clear request, no clarification
  - vague request with clarification and plan rejection
- README with setup and demo commands.
- Short write-up covering:
  - why LangGraph
  - state and reducers
  - routing decisions
  - HITL checkpointer and Store difference
  - tool calling and fallback
  - structured output and validation
  - messy-data handling
  - trade-offs and limitations
- Demo script with click-by-click steps.

## Tests

### Pure unit tests

Implemented in `server/tests/test_agent_units.py`:

- salary band with missing and predicted salaries
- dedupe reducer
- skill alias counting
- country inference
- demand and confidence thresholds
- fallback brief and renderer

Still to add:

- routing function tests
- graph tests with fake data
- API tests

### Graph tests with fake data

- clear request completes
- vague request pauses for clarification
- resume continues the same thread
- plan rejection replans
- too few postings broadens twice and then stops
- Store loads preferences on a second run

### API tests

- start, pause, resume, complete
- resume unknown or non-paused thread
- health flags
- secret values never appear in responses

## Current limitations

- Jobs data is fake until Adzuna keys are added.
- `InMemorySaver` and `InMemoryStore` are process-local.
- The API and UI are not built yet.
- Unit tests cover analysis and rendering; graph and API tests are still to add.
- The final assessment repository has not been prepared separately.

## Demo commands

```bash
uv run --directory server python -m cli.main --request "Data Analyst, Bangalore" --once
```

```bash
uv run --directory server python -m cli.main --request "Engineer, Texas" --once
```

```bash
uv run --directory server python -m cli.main --request "Astronaut, Bangalore" --once
```

The first shows a clear run and salary band. The second shows clarification and a USD
market. The third shows bounded broadening and a low-confidence caveat.
