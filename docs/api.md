# API Guide

Run the Talent Market Scout API locally and test every endpoint with `curl`.

## Run locally

```bash
cd server
uv run uvicorn main:app --reload --port 8000
```

Base URL:

```bash
BASE=http://localhost:8000
```

The API uses the same `.env` as the CLI. Important settings:

| Variable | Purpose | Default |
|---|---|---|
| `NIM_KEY` | NVIDIA NIM API key. Empty uses deterministic fallbacks. | unset |
| `NIM_MODEL` | Primary model for tool calls and structured output. | `nvidia/nemotron-3.5-bolt-e4b` |
| `NIM_FALLBACK_MODEL` | Fallback model after a structured-output failure. | `nvidia/nemotron-3-ultra-550b-a55b` |
| `JOBS_SOURCE` | `fake` or `adzuna`. Credentials alone do not enable Adzuna. | `fake` |
| `ADZUNA_APP_ID` | Adzuna application id. | unset |
| `ADZUNA_APP_KEY` | Adzuna application key. | unset |
| `ADZUNA_MAX_CALLS_PER_RUN` | Adzuna call budget per run. | `2` |
| `ADZUNA_TIMEOUT_SECONDS` | Adzuna request timeout. | `15` |
| `CORS_ORIGINS` | Comma-separated browser origins. | local Next.js origins |

`CORS_ORIGINS=*` allows every origin but disables credentialed CORS. The Next.js
client normally uses its same-origin proxy, so direct API CORS is not required.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health and configuration check |
| `POST` | `/api/runs` | Start a run; may complete or pause |
| `POST` | `/api/runs/{thread_id}/resume` | Resume a paused clarification or approval |
| `GET` | `/api/runs/{thread_id}` | Read current run state |
| `GET` | `/docs` | FastAPI Swagger UI |
| `GET` | `/redoc` | FastAPI ReDoc |
| `GET` | `/openapi.json` | OpenAPI schema |

There is no endpoint that lists all runs. Runs are stored in memory and are
available only by `thread_id` until the process restarts.

## Response envelope

All run endpoints return:

```json
{
  "thread_id": "run-abc123",
  "status": "paused",
  "interrupt": null,
  "plan": null,
  "result": null,
  "run_notes": [],
  "errors": []
}
```

Fields:

| Field | Meaning |
|---|---|
| `thread_id` | Checkpoint id used for resume and fetch |
| `status` | `paused` or `complete` for normal responses |
| `interrupt` | Pending clarification or plan approval |
| `plan` | Current search plan when available |
| `result` | Completed result; `null` while paused |
| `run_notes` | Human-readable execution notes |
| `errors` | Recovered model/tool errors; a completed run may still contain notes |

Completed `result` shape:

```json
{
  "brief_markdown": "# Data Analyst in Bangalore...",
  "brief": {},
  "analysis": {},
  "stats": {
    "tool_calls": 1,
    "unique_postings": 20,
    "broaden_rounds": 0
  },
  "postings": [
    {
      "id": "fake-001",
      "title": "Senior Data Analyst",
      "company": "Northstar Retail",
      "location": "Bangalore",
      "salary_min": 1200000,
      "salary_max": 1800000,
      "currency": "INR",
      "salary_is_predicted": false,
      "created": "2026-12-12T10:00:00+00:00",
      "redirect_url": "https://example.com/jobs/fake-001",
      "contract_type": "full_time",
      "source": "fake"
    }
  ]
}
```

`result.brief_markdown` is the narrative brief only. `result.postings` contains
every fetched opening, and the client renders that list before the brief. The
posting table is deterministic and does not consume LLM tokens.

## GET /api/health

```bash
curl -sS "$BASE/api/health" | jq
```

Example:

```json
{
  "status": "ok",
  "model_configured": true,
  "jobs_mode": "fake",
  "adzuna_configured": true
}
```

`model_configured` is `true` when `NIM_KEY` is set. `jobs_mode` is the active
`JOBS_SOURCE`. `adzuna_configured` only reports whether both Adzuna credentials
exist.

## POST /api/runs

Request body:

```json
{
  "user_id": "demo",
  "request": "Data Analyst, Bangalore",
  "auto_approve": true
}
```

| Field | Required | Default | Meaning |
|---|---|---|---|
| `user_id` | no | `demo` | Preference Store namespace |
| `request` | yes | — | Role and location; minimum length 2 |
| `auto_approve` | no | `false` | Skip the plan approval pause |

A clear request with `auto_approve:true` completes immediately:

```bash
curl -sS -X POST "$BASE/api/runs" \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"docs-clear","request":"Data Analyst, Bangalore","auto_approve":true}' \
  | jq '{thread_id, status, plan, stats: .result.stats, posting_count: (.result.postings | length), errors}'
```

Expected: `status` is `complete`, `posting_count` is `20` for the default fake
target, and `result.brief_markdown` is present.

### Clarification pause

Ambiguous requests pause even when `auto_approve` is `true`:

```bash
RESPONSE=$(curl -sS -X POST "$BASE/api/runs" \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"docs-clarify","request":"engineer","auto_approve":true}')

echo "$RESPONSE" | jq '{thread_id, status, interrupt}'
THREAD=$(echo "$RESPONSE" | jq -r .thread_id)
```

Expected interrupt:

```json
{
  "kind": "clarification",
  "request": "engineer",
  "questions": [
    "Which specific role and city or region should I search?"
  ]
}
```

### Plan approval pause

Start with `auto_approve:false`:

```bash
RESPONSE=$(curl -sS -X POST "$BASE/api/runs" \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"docs-approval","request":"Data Analyst, Bangalore","auto_approve":false}')

echo "$RESPONSE" | jq '{thread_id, status, interrupt, plan}'
THREAD=$(echo "$RESPONSE" | jq -r .thread_id)
```

Expected: `status` is `paused` and `interrupt.kind` is `plan_approval`.

## POST /api/runs/{thread_id}/resume

Request body:

```json
{
  "resume": {}
}
```

`resume` accepts a dict, boolean, or string. Use a dict for normal HITL flows.

### Resume clarification

```bash
curl -sS -X POST "$BASE/api/runs/$THREAD/resume" \
  -H 'Content-Type: application/json' \
  -d '{"resume":{"Which specific role and city or region should I search?":"Data Analyst in Bangalore"}}' \
  | jq '{status, plan, stats: .result.stats, errors}'
```

The dict keys are free-form answers; values are merged into the run's
clarification answers. A single note also works:

```bash
-d '{"resume":{"note":"Software Engineer in Austin, Texas"}}'
```

Expected: the run either completes or pauses again for plan approval if
`auto_approve` was `false`.

### Approve a plan

```bash
curl -sS -X POST "$BASE/api/runs/$THREAD/resume" \
  -H 'Content-Type: application/json' \
  -d '{"resume":{"approved":true,"feedback":""}}' \
  | jq '{status, plan, interrupt, stats: .result.stats, errors}'
```

Expected: `status` is `complete`.

A bare boolean is also accepted:

```bash
-d '{"resume":true}'
```

### Reject and revise a plan

```bash
curl -sS -X POST "$BASE/api/runs/$THREAD/resume" \
  -H 'Content-Type: application/json' \
  -d '{"resume":{"approved":false,"feedback":"Use a wider date window."}}' \
  | jq '{status, interrupt, plan, errors}'
```

Expected: `status` is `paused`, `interrupt.kind` is `plan_approval`, and the
returned plan reflects the feedback.

Resume again with `{"approved":true}` to finish.

## GET /api/runs/{thread_id}

Works for paused and completed runs:

```bash
curl -sS "$BASE/api/runs/$THREAD" | jq '{status, interrupt, plan, stats: .result.stats, errors}'
```

Unknown ids return `404`.

## Error responses

| Status | When |
|---|---|
| `404` | Unknown `thread_id` |
| `409` | Resume requested for a run that is not paused |
| `422` | Invalid request body, including a request shorter than 2 characters |
| `502` | The graph raised an unexpected agent/model error |

Examples:

```bash
curl -sS "$BASE/api/runs/does-not-exist" | jq

curl -sS -X POST "$BASE/api/runs/does-not-exist/resume" \
  -H 'Content-Type: application/json' \
  -d '{"resume":{"approved":true}}' | jq

curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/api/runs" \
  -H 'Content-Type: application/json' \
  -d '{"request":"x"}'
```

Resuming a completed run:

```bash
DONE=$(curl -sS -X POST "$BASE/api/runs" \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"docs-done","request":"Data Analyst, Bangalore","auto_approve":true}' \
  | jq -r .thread_id)

curl -sS -X POST "$BASE/api/runs/$DONE/resume" \
  -H 'Content-Type: application/json' \
  -d '{"resume":{"approved":true}}' | jq
```

Expected: `409` with `Run is not paused.`

## Test CORS

The default local origins are `http://localhost:3000` and
`http://127.0.0.1:3000`:

```bash
curl -i -X OPTIONS "$BASE/api/runs" \
  -H 'Origin: http://localhost:3000' \
  -H 'Access-Control-Request-Method: POST'
```

Expected: `200` and an `access-control-allow-origin` header.

For a deployed client:

```bash
CORS_ORIGINS=https://your-client.example.com \
uv run uvicorn main:app --port 8000
```

## Test the deployed API

Current deployment: `https://jov-agent.onrender.com`.

Render free-tier cold starts can take about 90 seconds:

```bash
DEPLOYED=https://jov-agent.onrender.com

curl -sS --max-time 90 "$DEPLOYED/api/health" | jq
```

The current deployment uses `jobs_mode: "fake"`, so these runs do not consume
Adzuna quota:

```bash
RESPONSE=$(curl -sS --max-time 90 -X POST "$DEPLOYED/api/runs" \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"docs-deployed","request":"Data Analyst, Bangalore","auto_approve":true}')

echo "$RESPONSE" | jq '{thread_id, status, stats: .result.stats, posting_count: (.result.postings | length), errors}'
```

If a run completes with a model error mentioning
`Tool-calling model failed: OpenAIInvalidRequestError: Error code: 400`, the
configured NIM model cannot call tools. The deterministic fallback still
finishes the run. Use a model such as
`nvidia/nemotron-3.5-lightning-30b-a3b` for tool calls.

## Automated API tests

Run the API tests only:

```bash
uv run python -m unittest tests.test_api -v
```

Run every server test:

```bash
uv run python -m unittest discover -s tests -v
```

API tests force `JOBS_SOURCE=fake`, clear NIM/Adzuna credentials for
determinism, and use a unique `user_id` per test. They cover health, clear runs,
clarification pauses, plan approval and rejection, completed-run fetch, 404s,
409s, invalid bodies, and secret redaction.

## Limitations

- Runs and preferences use in-memory stores. Restarting the API loses them.
- Use one worker. Multi-worker deployments would not share checkpoint state.
- The API does not write logs or sample files; use the CLI with `--save-run`.
- No auth or rate limiting is implemented in this assessment build.
