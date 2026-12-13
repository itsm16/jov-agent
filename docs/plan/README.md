# Plan index

This directory splits the assembled-agent plan into shared and surface-specific pieces.
The shared design is written once. The CLI and API docs only add what is different for
that surface.

| File | Covers | Status |
|---|---|---|
| [`01-shared-agent.md`](./01-shared-agent.md) | State, graph, nodes, models, tools, analysis, memory, errors | Implemented in `server/agent` |
| [`02-cli.md`](./02-cli.md) | Interactive CLI, run/resume loop, flags, output, Store demo | Implemented in `server/cli` |
| [`03-api.md`](./03-api.md) | FastAPI endpoints, request/response contract, streaming, lifecycle | Planned |
| [`04-delivery.md`](./04-delivery.md) | Evaluation mapping, phases, samples, tests, write-up, demo | Living checklist |

## Shared rule

If both surfaces need the same behaviour, it belongs in `server/agent/` and in
`01-shared-agent.md`.

Only these should be duplicated or discussed separately:

- how a run starts
- how a pause is presented to the user
- how a resume value is collected
- how output is transported
- how the process keeps checkpoints and preferences alive

Those differences live in `02-cli.md` and `03-api.md`.

## Current shape

```text
START -> intake -> assess_clarity
                      |
          +-----------+-----------+
          |                       |
       unclear                   clear
          |                       |
       clarify                    |
      (interrupt)                 |
          |                       |
          +-----------------------+
                      |
                      v
                 plan_search
                      |
          +-----------+-----------+
          |                       |
   auto_approve              human approval
          |                    (interrupt)
          +-----------+-----------+
                      |
                      v
               fetch_postings
                      |
              enough postings?
                |          |
               yes         no, broaden left
                |          |
                |          v
                |       broaden
                |          |
                |          +--> fetch_postings
                v
          analyze_postings
                |
                v
           write_brief
                |
                v
             finalize -> END
```

## Run the current CLI

From the repository root:

```bash
uv run --directory server python -m cli.main --request "Data Analyst, Bangalore" --once
```

See [`02-cli.md`](./02-cli.md) for interactive and memory demonstrations.
