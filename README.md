# Server

FastAPI + LangGraph backend for the Talent Market Scout agent.


## Setup

```bash
uv sync
```

Create `.env` from `.env.example` and fill in `NIM_KEY` plus the Adzuna keys.

```bash
cp .env.example .env
```

### Job source and model

`JOBS_SOURCE` chooses where postings come from:

- `fake` (default): synthetic postings, zero Adzuna calls.
- `adzuna`: live Adzuna results.

Set it inline for one run, for example `JOBS_SOURCE=adzuna`, or use the sample
commands below.

`NIM_MODEL` chooses the chat/tool-calling model. If omitted, the code default is
`nvidia/nemotron-3.5-bolt-e4b`. At the time of writing, the hosted NIM
tool-calling function for that model is degraded and returns a 400 error. Use
`nvidia/nemotron-3.5-lightning-30b-a3b` or
`nvidia/nemotron-3-ultra-550b-a55b` for live tool-calling runs.

The settings are independent: `JOBS_SOURCE` controls postings and `NIM_MODEL`
controls the LLM. Adzuna credentials alone do not enable Adzuna; `JOBS_SOURCE`
must be `adzuna`. Check `samples/fake/.../meta.json` or
`samples/adzuna/.../meta.json` to confirm what actually ran.

## CLI

Samples are split by posting source. Each command writes only the six sample
artifacts to `samples/fake/...` or `samples/adzuna/...`; logs stay under
`logs/` and are git-ignored. Run ambiguous requests in a real terminal so the
clarification questions and answers are captured. See
[`docs/misc.md`](docs/misc.md) for common setup questions.

### Fake source

Clear request:

```bash
JOBS_SOURCE=fake \
NIM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --no-approve \
  --save-run samples/fake/clear-data-analyst \
  --log-file logs/fake/clear-data-analyst.log \
  --once
```

Ambiguous request:

```bash
JOBS_SOURCE=fake \
NIM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b \
uv run python -m cli.main \
  --request "Engineer, Texas" \
  --postings 20 \
  --save-run samples/fake/ambiguous-engineer-texas \
  --log-file logs/fake/ambiguous-engineer-texas.log \
  --once
```

### Adzuna source

Clear request — costs one Adzuna call:

```bash
JOBS_SOURCE=adzuna \
NIM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --no-approve \
  --save-run samples/adzuna/clear-data-analyst \
  --log-file logs/adzuna/clear-data-analyst.log \
  --once
```

Ambiguous request — costs one Adzuna call; run interactively:

```bash
JOBS_SOURCE=adzuna \
NIM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b \
uv run python -m cli.main \
  --request "Engineer, Texas" \
  --postings 20 \
  --save-run samples/adzuna/ambiguous-engineer-texas \
  --log-file logs/adzuna/ambiguous-engineer-texas.log \
  --once
```

`--save-run` writes `request.txt`, `questions.json`, `plan.json`,
`brief.json`, `brief.md`, `postings.json`, and `meta.json`. `postings.json`
contains all fetched postings; the Markdown brief only lists the top eight. It
never writes a log into the sample directory. `--log-file` is separate and
optional.

### Flags

| Flag | Meaning |
|---|---|
| `--request "role, location"` | Start without the request prompt |
| `--postings N` | Target postings, 1-200; default 20 |
| `--log-file PATH` | Opt-in appended log file |
| `--save-run DIR` | Opt-in sample-run artifact directory |
| `--user demo` | Preference Store namespace |
| `--thread-id ID` | Reuse a checkpoint thread in this process |
| `--no-approve` | Skip the plan approval pause |
| `--once` | Exit after one search |

`--postings 20` uses one Adzuna page. `--postings 200` uses four pages and
therefore four Adzuna calls. The normal two-call cap is raised automatically
for an explicit larger target.

The log contains the request, questions and answers, plan decisions, tool
attempts, errors, run notes, final brief JSON, Markdown brief, and stats.
`NIM_KEY`, `ADZUNA_APP_KEY`, and `ADZUNA_APP_ID` are redacted. `logs/` is
git-ignored.

## API

```bash
uv run uvicorn main:app --reload --port 8000
```

- `POST /api/runs`
- `POST /api/runs/{thread_id}/resume`
- `GET /api/runs/{thread_id}`
- `GET /api/health`

## Tests

```bash
uv run python -m unittest discover -s tests -v
```

## Limitations

- `InMemorySaver` and `InMemoryStore` are process-local.
- The API uses one worker; paused runs do not survive a restart.
- Salary data is incomplete for many Adzuna postings.
- Large-postings LLM batch analysis is not implemented yet.
- The Next.js UI is still a placeholder.

---
---
<br/>
<br/>


# Graph


```mermaid
flowchart TD
    START([START]) --> INTAKE[Intake]
    INTAKE --> ASSESS[Assess Clarity]

    ASSESS -->|Unclear| CLARIFY[Clarify]
    CLARIFY --> ASSESS
    ASSESS -->|Clear or max rounds| PLAN[Plan Search]

    PLAN -->|Auto approve disabled| APPROVE[Approve Plan]
    PLAN -->|Auto approve enabled| FETCH[Fetch Postings]

    APPROVE -->|Not approved, rounds remaining| PLAN
    APPROVE -->|Approved or max rounds| FETCH

    FETCH -->|Insufficient postings, rounds remaining| BROADEN[Broaden Search]
    BROADEN --> FETCH

    FETCH -->|Sufficient postings or stop condition| ANALYZE[Analyze Postings]

    ANALYZE --> BRIEF[Write Brief]
    BRIEF --> FINALIZE[Finalize]
    FINALIZE --> END([END])

```