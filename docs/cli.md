# CLI Guide

The CLI runs the same LangGraph agent as the API, with interactive
clarification, plan approval, saved samples, and optional logs.

## Run

```bash
cd server
uv run python -m cli.main
```

Basic request:

```bash
uv run python -m cli.main --request "Data Analyst, Bangalore" --once
```

Environment:

| Variable | Purpose | Default |
|---|---|---|
| `NIM_KEY` | NVIDIA NIM API key. Empty uses deterministic fallbacks. | unset |
| `NIM_MODEL` | Primary model. | `nvidia/nemotron-3.5-bolt-e4b` |
| `NIM_FALLBACK_MODEL` | Fallback model. | `nvidia/nemotron-3-ultra-550b-a55b` |
| `JOBS_SOURCE` | `fake` or `adzuna`. | `fake` |
| `ADZUNA_APP_ID` | Adzuna application id. | unset |
| `ADZUNA_APP_KEY` | Adzuna application key. | unset |
| `ADZUNA_MAX_CALLS_PER_RUN` | Adzuna call budget. | `2` |
| `ADZUNA_TIMEOUT_SECONDS` | Adzuna timeout. | `15` |

Adzuna credentials alone do not enable live results. Set
`JOBS_SOURCE=adzuna` explicitly.

## Flags

```text
--request REQUEST     Role and location to search.
--user USER           Preference Store user id.
--thread-id THREAD_ID Checkpoint thread id.
--postings POSTINGS   Target postings to fetch (1-200).
--log-file LOG_FILE   Optional appended, secret-redacted run log.
--save-run SAVE_RUN   Optional sample artifact directory.
--no-approve          Skip the plan approval interrupt.
--once                Exit after one search.
```

| Flag | Notes |
|---|---|
| `--request` | If omitted, the CLI prompts for a role and location |
| `--user` | Defaults to `demo`; affects saved preferences |
| `--thread-id` | In-memory checkpoint id; not durable across processes |
| `--postings` | Default `20`; must be `1`-`200` |
| `--log-file` | Opt-in; never written into the sample directory |
| `--save-run` | Opt-in; writes `request.txt`, `questions.json`, `plan.json`, `brief.json`, `brief.md`, `postings.json`, `meta.json` |
| `--no-approve` | Skips only the approval pause; sample saving still works |
| `--once` | Stops after one search instead of asking for another |

`--postings 20` uses one Adzuna page and one call. `--postings 200` uses four
pages and four calls; the normal per-run Adzuna cap is raised for an explicit
larger target. A target is an upper bound, not a guarantee.

## Interactive flow

In a real terminal the CLI can show:

1. Clarification questions for broad requests.
2. A proposed search plan.
3. Approval, rejection, or feedback for a revised plan.
4. The final numbered posting list and narrative brief.
5. A prompt to run another search with saved preferences.

The output order is:

```text
All N openings
  deterministic numbered table with source links
---
narrative market brief
run notes
errors
stats
```

The posting table does not use LLM tokens.

## Non-interactive behavior

When stdin is not a terminal:

- Clarification is auto-answered with a best-judgment note.
- The plan is auto-approved.
- The process exits after one run unless invoked differently.

This is useful for smoke tests, but it cannot capture real clarification answers.
Run ambiguous samples in a real terminal.

## Test: help output

```bash
uv run python -m cli.main --help
```

## Test: fake clear run

This forces fake postings and disables model calls, so it is offline and uses no
Adzuna quota:

```bash
NIM_KEY= \
JOBS_SOURCE=fake \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --no-approve \
  --once
```

Expected: `All 20 openings` is printed first, followed by the narrative brief,
run notes, and stats.

Save a complete sample:

```bash
NIM_KEY= \
JOBS_SOURCE=fake \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --no-approve \
  --save-run /tmp/scout-fake-clear \
  --log-file /tmp/scout-fake-clear.log \
  --once
```

Inspect the artifacts:

```bash
ls /tmp/scout-fake-clear
sed -n '1,12p' /tmp/scout-fake-clear/brief.md
jq 'length' /tmp/scout-fake-clear/postings.json
```

Expected files:

```text
request.txt
questions.json
plan.json
brief.json
brief.md
postings.json
meta.json
```

`brief.md` starts with the numbered postings table, then the narrative brief.
`postings.json` contains every fetched posting. `brief.json` contains the
structured narrative fields only.

## Test: ambiguous clarification

Run this in a real terminal so clarification answers are captured:

```bash
NIM_KEY= \
JOBS_SOURCE=fake \
uv run python -m cli.main \
  --request "Engineer, Texas" \
  --postings 20 \
  --save-run /tmp/scout-fake-ambiguous \
  --log-file /tmp/scout-fake-ambiguous.log \
  --once
```

Expected:

- The CLI asks a clarification question.
- Your answer is stored in `questions.json`.
- The CLI asks for plan approval unless you passed `--no-approve`.
- `brief.md` and `postings.json` are written after completion.

## Test: plan rejection

Run a clear request in a real terminal without `--no-approve`:

```bash
NIM_KEY= \
JOBS_SOURCE=fake \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --save-run /tmp/scout-fake-replan \
  --once
```

At the approval prompt, answer `n` and provide feedback. The CLI should show a
revised plan and ask again. Approving the revised plan completes the run.

## Test: live Adzuna

Requires `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`. This consumes Adzuna quota:

```bash
JOBS_SOURCE=adzuna \
NIM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --no-approve \
  --save-run /tmp/scout-adzuna-clear \
  --log-file /tmp/scout-adzuna-clear.log \
  --once
```

Verify the source in the sample metadata:

```bash
jq '{jobs_source, target_postings, stats}' /tmp/scout-adzuna-clear/meta.json
```

Expected: `"jobs_source": "adzuna"`. The live result may contain fewer than 20
postings after deduplication.

## Test: logs and redaction

```bash
NIM_KEY= \
JOBS_SOURCE=fake \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --no-approve \
  --log-file /tmp/scout.log \
  --once

rg 'run_start|interrupt|run_finished' /tmp/scout.log
```

Logs contain the request, questions, answers, plan decisions, tool attempts,
errors, notes, brief JSON, Markdown brief, and stats. `NIM_KEY`,
`ADZUNA_APP_ID`, and `ADZUNA_APP_KEY` values are redacted.

Logs are opt-in. `--save-run` never writes a log into the sample directory.

## Test: model tool calls

The default `nvidia/nemotron-3.5-bolt-e4b` has been provider-degraded for tool
calls. Use Lightning for a tool-calling run:

```bash
JOBS_SOURCE=fake \
NIM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b \
uv run python -m cli.main \
  --request "Data Analyst, Bangalore" \
  --postings 20 \
  --no-approve \
  --once
```

If the provider returns `DEGRADED function cannot be invoked` or a 400, the
deterministic fallback still completes the run. An empty `NIM_KEY` skips the
model entirely.

## Automated CLI tests

Run CLI tests only:

```bash
uv run python -m unittest tests.test_cli -v
```

Run every server test:

```bash
uv run python -m unittest discover -s tests -v
```

CLI tests cover posting targets, Adzuna call caps, log redaction, opt-in
behavior, and sample artifact creation including postings-first `brief.md`.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Fake jobs saved while expecting live | `JOBS_SOURCE` not set | Use `JOBS_SOURCE=adzuna` |
| Clarification questions are missing | Non-interactive shell | Run in a real terminal |
| `--postings 200` uses four calls | Adzuna page size is 50 | Use a smaller target |
| Fewer than 20 results | Deduplication or live result shortage | Treat target as an upper bound |
| Model 400/tool error | Default bolt model tool-calling issue | Set `NIM_MODEL` to Lightning |
| `--thread-id` does not resume an old process | In-memory checkpointer | Use it within the same process only |
| No files written | Neither save/log flag was passed | Add `--save-run` and/or `--log-file` |
