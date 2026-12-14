# Talent Market Scout — Write-up

## Architecture

The agent is the core of the system. It is one shared LangGraph `StateGraph`, with typed state and deterministic routing.

```text
intake
  -> assess_clarity
       -> clarify -> assess_clarity
  -> plan_search
       -> approve_plan -> plan_search
  -> fetch_postings
       -> broaden -> fetch_postings
  -> analyze_postings
  -> write_brief
  -> finalize
```

The graph controls execution order. The LLM is used for four things: clarity assessment, search planning, tool selection, and brief writing. It returns structured Pydantic output.

Postings and analysis are not written by the model. `search_jobs` returns postings; the app deduplicates, validates, analyses salary/skills/demand, filters evidence IDs, and renders the full posting list. The LLM writes the narrative brief only.

Two constraints complete the agent behaviour:

- `intake` loads saved preferences; `finalize` saves them.
- `fetch_postings` supports fake/Adzuna sources, pagination, and deterministic tool fallback.

State is split by purpose: normal fields replace values, while `postings`, `attempts`, `errors`, and `run_notes` use reducers. Postings deduplicate by ID or a title/company/location fingerprint.

### Shared with CLI and API

Both surfaces use the same agent modules and the same graph; only input/output transport differs.

- **CLI** — Interactive terminal surface with logs and sample output.
- **API** — FastAPI wrapper with run, resume, and state-read endpoints.

## Human-in-the-loop

HITL is implemented at two bounded pause points. Before searching, `clarify` pauses when the role or location is unclear; the user's answers resume the same thread. After planning, `approve_plan` pauses for approval or rejection with feedback; rejection goes back to planning.

Both use `interrupt()`. When the graph pauses, the checkpointer stores state under the `thread_id`. The API returns a paused response; the CLI prompts in the terminal. Resume invokes the same graph with the same `thread_id` and `Command(resume=...)`, so execution continues from the paused step.

Human input supplies clarification answers or plan feedback; it does not choose graph routing. Clarification is capped at one round, approval at two attempts, and `auto_approve` skips plan approval only. The checkpointer holds run state; the Store holds preferences across runs.

## Failure modes

- **Memory problems:** The checkpointer and Store are in memory. A restart loses paused threads and preferences, and a second worker cannot see another worker's runs. LLM calls are also stateless, so answers and feedback must be carried in `ScoutState`.
- **Resume problems:** Resume only works with the same `thread_id`. An unknown thread returns `404`, and resuming a thread that is not paused returns `409`. If the client loses the thread ID or the process restarts, the paused run cannot be recovered.
- **Clarification problems:** The clarity model can miss ambiguity or return no useful questions. Model failure falls back to rule-based clarity, and `clarify` has a default question. If clarity is still wrong, the agent may proceed after one round. There is no free-form mid-flow Q&A; only structured clarification and plan feedback.
- **Model and tool failures:** Structured output can fail, and the default NIM model has failed tool-call formatting with provider errors. The graph tries the fallback model, then deterministic clarity/plan/tool/brief fallbacks. Bad tool arguments are normalised, invalid postings are skipped, and evidence IDs are filtered. The model can also vary the wording and number of clarification questions or search titles for the same request. For Adzuna, the app deterministically uses the first title only, because passing a generated title list as one query can produce zero postings.
- **Jobs data failures:** Adzuna can time out, return `429` or HTTP errors, or send invalid JSON. The run records the error and continues with the postings it has. Sparse results trigger at most two broaden rounds; after that, the brief is lower confidence and caveats are added.


## What's Next

- **Redis queue + worker** — makes runs asynchronous, so simultaneous requests are queued and processed in the background instead of blocking API calls.
- **Redis key-value store** — persists paused run state, so interrupt and resume can continue later without relying on in-memory checkpoints.
- **mem0 / vector store** — stores small user facts and preferences as natural-language memories, retrieved semantically when useful; exact fields stay in the database. For example: “lives in India”, “prefers hybrid work”.