# Misc FAQ

Short answers to recurring setup and run questions. The main commands are in
[`../README.md`](../README.md). Full references live in [`api.md`](api.md) and
[`cli.md`](cli.md).

## Which jobs source is used?

`JOBS_SOURCE` decides:

- `fake` is the default. It uses synthetic postings and consumes no Adzuna calls.
- `adzuna` uses the live Adzuna API.

Adzuna credentials alone do not enable Adzuna. You must also set
`JOBS_SOURCE=adzuna`.

## Why keep fake and Adzuna samples separate?

Fake samples are synthetic and cost zero Adzuna calls. Adzuna samples prove the
live source worked. Keeping them under `samples/fake/` and `samples/adzuna/`
makes the source obvious and avoids mixing generated and live data. Each
`meta.json` still records the actual `jobs_source`.

## Why did my Adzuna command still save fake jobs?

The source was not selected. The default in `agent/adzuna.py` is `fake`, so this:

```bash
uv run python -m cli.main --request "Data Analyst, Bangalore" --once
```

uses fake postings even when Adzuna keys exist. Use:

```bash
JOBS_SOURCE=adzuna uv run python -m cli.main --request "Data Analyst, Bangalore" --once
```

Confirm the saved sample has `"jobs_source": "adzuna"` in `meta.json`.

## Why did an ambiguous request skip the questions?

An earlier version accepted a model response with `clear=false` and an empty
`questions` list, so routing went straight to planning. Routing now pauses for
clarification whenever the model sets `clear=false`, even if it forgot to write
a question; the clarification node supplies a generic question as a safety net.
The model decides whether a role or location is too broad, so there is no fixed
list of countries, states, or cities. Regenerate old samples to capture the new
Q&A.

## Does the brief list every posting?

The brief itself is narrative only. Every fetched posting is rendered
deterministically in a numbered table, placed before the brief in the client
and in `brief.md`. Each number and title links to its source listing.
`postings.json` remains the machine-readable copy with the full posting records.

## Why does `--postings 200` use four Adzuna calls?

Adzuna returns at most 50 results per page. The CLI calculates:

```text
200 / 50 = 4 pages
```

It also raises the normal per-run call cap automatically for an explicit larger
target. `--postings 20` uses one page and one call.

## Why did I get 198 postings instead of 200?

The target is an upper bound, not a guarantee. The graph deduplicates by posting
ID, or by title/company/location when the ID is missing. Duplicate Adzuna results
can therefore reduce the final count.

## Why does `nvidia/nemotron-3.5-bolt-e4b` fail tool calls?

At the time of writing, NVIDIA's hosted NIM endpoint returns a 400 for that
model's tool-calling function:

```text
DEGRADED function cannot be invoked
```

That is a provider-side model/tool availability issue, not an Adzuna or LangGraph
bug. The run catches it and falls back to deterministic search, but the error is
recorded in the sample.

## Why use the lightning or ultra model instead?

These models returned successful tool calls during testing:

- `nvidia/nemotron-3.5-lightning-30b-a3b`
- `nvidia/nemotron-3-ultra-550b-a55b`

`NIM_MODEL` only changes the LLM. It does not change the jobs source. For clean
live samples use, for example:

```bash
JOBS_SOURCE=adzuna \
NIM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b \
uv run python -m cli.main --request "Data Analyst, Bangalore" --postings 20 --once
```

## What happens if I omit `NIM_MODEL`?

The code default is used: `nvidia/nemotron-3.5-bolt-e4b`. That is why the same
command without `NIM_MODEL` can still show the tool-calling error. The model used
for a run is recorded in `meta.json` and in the log's `run_config`.

## Why keep logs out of `samples/`?

`samples/fake/` and `samples/adzuna/` are for submission artifacts. Each run
directory contains:

```text
request.txt
questions.json
plan.json
brief.json
brief.md
postings.json
meta.json
```

`postings.json` contains every fetched posting. `brief.md` renders those
postings first, with numbered rows and source links, then appends the narrative
brief.

Logs are local run transcripts, so they go in `logs/`, which is git-ignored.
`samples/**/*.log` is also ignored as a safety net.

## How do I test the deployed API?

Use the live URL and the `curl` examples in
[`Test the deployed API`](../README.md#test-the-deployed-api). Start with
`/api/health`, then test a clear request, an ambiguous request, and a resume.
The current Render deployment uses the fake jobs source, so those calls do not
consume Adzuna quota. The first request after idle may take up to about 90
seconds.

## Why does the API not write logs or samples?

The CLI is the source of the submitted samples. The API returns the run state,
notes, errors, brief, and Markdown in JSON, so API-side file writing is not needed
for this assessment. Avoiding it also avoids multi-worker file-concurrency and
path-safety issues.

## Does `--no-approve` stop sample recording?

No. `--no-approve` only skips the plan approval pause. `--save-run` still writes
the sample after the run finishes. Without `--no-approve`, a real terminal shows
the plan approval prompt; a non-interactive shell auto-approves.

## Why run the ambiguous sample in a real terminal?

When stdin is not a terminal, the CLI auto-answers clarification and
auto-approves the plan. That prevents `questions.json` from capturing genuine
human answers. Run the ambiguous sample interactively.

## Why use `NIM_KEY=` in offline commands?

An empty `NIM_KEY` disables live model calls and uses deterministic fallbacks.
That is useful for fake-source tests. It does not select the jobs source; use
`JOBS_SOURCE=fake` for offline postings or `JOBS_SOURCE=adzuna` for live postings.

## Why is 20 the default posting target?

It is one Adzuna page, so it is the cheapest useful live run. The larger 200
target is kept as the pagination and call-budget edge case.

## Why is there no `--source` flag?

`JOBS_SOURCE` is the current switch, which keeps the source configurable without
changing CLI arguments. A `--source fake|adzuna` flag would be a reasonable
future convenience if the env-var form keeps causing confusion.
