# Shared agent plan

This is the part both the CLI and API reuse. The implementation lives in
`server/agent/`.

## Goal

Turn the separate experiments into one agent that can:

1. Read a hiring request.
2. Ask for missing details and resume after the answer.
3. Build and optionally approve a search plan.
4. Call a jobs tool.
5. Broaden the search when the result set is too small.
6. Analyse postings deterministically.
7. Write a structured market brief.
8. Save preferences for the next run.

The CLI and API both run this graph. They differ in how a request starts and how a
paused run is presented and resumed, not in the agent logic.

## Package layout

```text
server/agent/
  state.py       ScoutState and reducers
  models.py      Pydantic request, plan, posting, analysis, and brief models
  prompts.py     Clarity, plan, and brief prompts
  llm.py         NIM/OpenAI-compatible client, fallback, structured calls
  tools.py       search_jobs tool with fake and Adzuna sources
  analysis.py    Salary, skills, demand, confidence, caveats
  nodes.py       Graph nodes and routing
  graph.py       StateGraph assembly and compilation
  render.py      MarketBrief -> Markdown
```

## State

`ScoutState` is a `TypedDict` with `total=False` because not every key exists at the
start of a run.

| Key | Meaning | Merge rule |
|---|---|---|
| `user_id` | Preference namespace | Replace |
| `request` | Original request | Replace |
| `auto_approve` | Skip the plan approval pause | Replace |
| `preferences` | Loaded `UserPreferences` | Replace |
| `clarity` | Normalised clarity result | Replace |
| `answers` | Clarification answers | Merged in `clarify` |
| `clarification_rounds` | Number of question rounds | Replace |
| `plan` | `SearchPlan` data | Replace |
| `plan_feedback` | Rejection feedback | Replace |
| `plan_approved` | Approval result | Replace |
| `approval_rounds` | Number of approval attempts | Replace |
| `broaden_rounds` | Number of broadened searches | Replace |
| `postings` | Collected postings | `merge_postings` |
| `attempts` | Tool-call trace | `operator.add` |
| `errors` | Recoverable failures | `operator.add` |
| `run_notes` | Human-readable trace | `operator.add` |
| `analysis` | `MarketAnalysis` data | Replace |
| `brief` | `MarketBrief` data | Replace |
| `brief_markdown` | Rendered output | Replace |
| `status` | Current phase | Replace |

`merge_postings` deduplicates by `id`, falling back to title, company, and location.
This is why the fake tool can return duplicates and the graph still counts unique jobs.

## Graph

```text
+-------+
| START |
+---+---+
    |
    v
+--------+
| intake |
+---+----+
    |
    v
+----------------+
| assess_clarity |
+---+------------+
    |
    +-- clear ----------------------> plan_search
    |
    +-- unclear, rounds left -------> clarify
                                          |
                                          v
                                     interrupt()
                                          |
                                          v
                                     Command(resume)
                                          |
                                          +--> assess_clarity
    |
    +-- unclear, rounds exhausted -> plan_search

plan_search
    |
    +-- auto_approve --------------> fetch_postings
    |
    +-- approval required ---------> approve_plan
                                          |
                                          v
                                     interrupt()
                                          |
                                          v
                                     Command(resume)
                                          |
                                          +-- approved --> fetch_postings
                                          |
                                          +-- rejected --> plan_search

fetch_postings
    |
    +-- enough postings -----------> analyze_postings
    |
    +-- too few, broadens left ----> broaden --> fetch_postings
    |
    +-- too few, no broadens left -> analyze_postings

analyze_postings -> write_brief -> finalize -> END
```

## Run flow after approval

The normal path from a request to the final output is:

1. `plan_search` produces a `SearchPlan`.
2. `approve_plan` pauses with `interrupt()` unless `auto_approve` is true. The CLI
   or API resumes the same thread with `Command(resume=...)`.
3. `fetch_postings` gives the model the `search_jobs` tool. The model chooses the
   tool arguments; Python executes the tool. If the model fails or returns no tool
   call, Python calls the same tool deterministically.
4. Python paginates toward the target, validates each row with `JobPosting`,
   deduplicates through `merge_postings`, and keeps the target count (20 by default,
   up to 200, or fewer when the source has no more results).
5. The run returns every kept posting. The CLI renders them, the API includes them in
   `result.postings`, and the client displays them.
6. `write_brief` sends the deterministic analysis plus a compact top-8 evidence
   subset to the model. The model writes narrative fields only.
7. `write_brief` checks evidence IDs and enforces deterministic metrics, then renders
   the narrative brief as Markdown in `brief_markdown`. The surface renders the full
   posting list separately, and `finalize` saves preferences and returns the completed
   state.

## Nodes

| Node | Kind | What it does |
|---|---|---|
| `intake` | Deterministic | Loads `UserPreferences` from the Store |
| `assess_clarity` | LLM + Pydantic | Returns `ClarityAssessment`; corrects missing location/country from preferences and location hints |
| `clarify` | `interrupt()` | Sends questions, merges answers, increments the round count |
| `plan_search` | LLM + Pydantic | Returns `SearchPlan`; includes rejection feedback when replanning |
| `approve_plan` | `interrupt()` | Accepts or rejects the plan with feedback |
| `fetch_postings` | Model + tool | Lets the model choose `search_jobs` calls; falls back to deterministic calls |
| `broaden` | Deterministic | Increases date window and result count, adds the base role, increments broadens |
| `analyze_postings` | Deterministic | Builds `MarketAnalysis` |
| `write_brief` | LLM + Pydantic | Produces `MarketBrief`; deterministic fields are enforced afterwards |
| `finalize` | Deterministic | Saves preferences and marks the run complete |

## Pydantic models

| Model | Purpose |
|---|---|
| `ClarityAssessment` | Normalised role, location, country, seniority, questions, assumptions |
| `SearchPlan` | Title variants, location, country, date window, page size, rationale |
| `JobPosting` | Adzuna-shaped posting with id, company, salary fields, currency, URL, source |
| `SalaryBand` | Currency, min, median, max, sample size, predicted exclusions |
| `SkillCount` | Skill and posting count |
| `MarketAnalysis` | Salary, skills, seniority, work modes, demand, confidence, outlook, caveats |
| `MarketBrief` | Summary, salary, skills, demand, outlook, recommendations, caveats, evidence |
| `UserPreferences` | Currency, country, default location, seniority |

Pydantic checks the shape of model output. It does not prove the content is correct.
The graph therefore also validates evidence IDs and replaces salary, demand, outlook,
skills, and caveats with deterministic values.

## Tool

`search_jobs` is the only agent tool. It keeps an Adzuna-shaped signature for both
sources:

```text
search_jobs(what, where, country, max_days_old, results_per_page, page)
```

The fake source returns deterministic JSON results with:

- postings per role family
- mixed locations and work modes
- missing salaries
- predicted salaries
- duplicate postings
- contract and full-time roles

During `fetch_postings`, the model chooses the tool arguments through `bind_tools`, but
Python executes `search_jobs`. If the model does not call the tool, the node calls it
deterministically for up to three plan titles. The Adzuna source uses the same
arguments and result shape, so the rest of the graph does not change.

## Analysis

Analysis is deterministic so that the brief cannot invent numbers.

### Salary

- Drops predicted salaries from the band and counts them separately.
- Picks the most common currency.
- Uses the midpoint of min and max when both exist.
- Reports min, median, max, sample size, and exclusions.
- Adds a caveat when only some postings have salary data.

### Skills

- Uses an alias map, so `Power BI`, `powerbi`, and `PowerBI` count as one skill.
- Counts a skill once per posting, not once per mention.
- Returns the top recurring skills.

### Other signals

- Seniority from title words.
- Work mode from title and description.
- Demand from unique posting count.
- Confidence from sample size, salary coverage, and errors.
- Outlook from demand and salary coverage.

### Caveats

Caveats are generated for:

- no postings
- no usable salary data
- excluded predicted salaries
- partial salary coverage
- mixed currencies
- broadened searches
- small samples
- tool or model errors

## Brief

The model receives the deterministic analysis and a compact top-8 evidence subset of
the postings, then returns `MarketBrief`. It does not receive the full posting list.
The app renders every posting separately, so the model never writes the posting table.

After the model returns, the node enforces:

- evidence IDs must exist in the fetched postings
- salary comes from `salary_summary`
- demand and outlook come from the analysis
- skills come from the analysis
- caveats merge the model caveats with the analysis caveats

If the model fails, a deterministic brief is built from the same analysis.

## Memory

Two separate mechanisms are used.

### Checkpointer

`InMemorySaver` stores the paused thread so `interrupt()` can resume with
`Command(resume=...)`.

This is per thread and per process. A server restart loses paused runs.

### Store

`InMemoryStore` stores preferences under `("scout", user_id)` and key `preferences`.

This is cross-thread but still process-local. The CLI keeps one graph instance alive so
a second run can load the first run's preferences. The API also keeps one compiled graph
per process, so a restart loses paused threads and preferences.

### Thread lifecycle

Every invoke is bound to a `thread_id` in `config["configurable"]`.

1. The CLI creates `cli-<user>-<suffix>` or accepts `--thread-id`; the API creates
   `run-<uuid>`.
2. The first invoke runs until the graph completes or hits `interrupt()`.
3. The checkpointer stores that thread's state and pending interrupt.
4. The surface collects the resume value and invokes the same graph with the same
   `thread_id` and `Command(resume=value)`.
5. The graph continues from the paused node with the merged state.
6. The API reports `404` for an unknown thread and `409` when the thread is not paused;
   the CLI handles the same cases inside its resume loop.

Threads are isolated state, not chat sessions. The graph carries only the structured
fields in `ScoutState`; there is no free-form conversation history.

## Error handling

| Failure | Handling |
|---|---|
| Missing `NIM_KEY` | Deterministic clarity, plan, tool, and brief fallbacks |
| Structured output failure | Try fallback model, then deterministic fallback |
| Model returns no tool calls | Deterministic tool calls |
| Bad tool arguments | Normalise aliases and filter to the allowed schema |
| Invalid posting | Skip it and record an error |
| Too few postings | Broaden up to two times, then analyse with caveats |
| Brief model failure | Deterministic brief |
| Store failure | Record an error and continue |

## Shared acceptance criteria

1. A clear request can go from intake to brief without a clarification pause.
2. A vague request pauses for questions and resumes.
3. A plan can be approved or rejected.
4. The model calls the jobs tool and the graph deduplicates results.
5. Too few results trigger a bounded broaden loop.
6. The brief contains salary, skills, demand, confidence, caveats, and evidence.
7. A second run can load saved preferences.
8. Model or tool failures produce caveats or fallbacks instead of a crash.

## LangGraph and LangChain API map

This is the implementation map from agent behaviour to the APIs that provide it.
LangGraph supplies graph execution, state, interrupts, threads, checkpoints, and the
Store. LangChain supplies the LLM client, messages, and tool binding. Pydantic supplies
the structured schemas returned by the model.

| Agent behaviour | API used | What it does here |
|---|---|---|
| State definition | `ScoutState(TypedDict)` | Declares the mutable fields shared by all nodes. |
| State merging | `Annotated[..., merge_postings]`, `operator.add` | Replaces normal fields; deduplicates postings and appends attempts, errors, and notes. |
| Graph construction | `StateGraph(ScoutState)`, `add_node`, `add_edge`, `START`, `END` | Registers the ten nodes and the fixed edges between them. |
| Conditional routing | `add_conditional_edges` plus `route_after_*` functions | Chooses clarify/plan, approval/fetch, or broaden/analyse from current state. |
| Graph compilation | `.compile(checkpointer=..., store=...)` | Builds the executable graph and attaches thread and preference memory. |
| Starting a run | compiled `.invoke(initial_state, config)` with `START -> intake` | Starts the graph at `intake`, which loads preferences before clarity assessment. |
| Thread scoping | `config["configurable"]["thread_id"]` | Selects the checkpoint namespace for one run and every later resume. |
| Pausing the workflow | `interrupt(payload)` from `langgraph.types` | Stops inside `clarify` or `approve_plan` and exposes the payload to the surface. |
| Resuming the workflow | `Command(resume=value)` plus `.invoke(..., same_config)` | Continues the paused thread with the user's answers or approval decision. |
| Reading a pause | `result["__interrupt__"]` and `snapshot.interrupts` | Lets the CLI and API detect and return the pending interrupt. |
| Reading current state | `graph.get_state(config)` | Supplies the API's `GET /api/runs/{thread_id}` response. |
| Per-thread memory | `InMemorySaver` | Stores graph checkpoints and paused state for each thread, per process. |
| Cross-run memory | `InMemoryStore` | Stores preferences under `("scout", user_id)` / `preferences`. |
| Store access from nodes | `Runtime` and `runtime.store.get` / `runtime.store.put` | Loads preferences in `intake` and saves them in `finalize`. |
| Tool definition | `@tool` on `search_jobs` | Exposes one jobs tool with a typed argument schema. |
| Tool binding | `model.bind_tools([search_jobs])` | Lets the model choose whether and how to call the jobs tool. |
| Tool execution | `AIMessage.tool_calls`, `ToolMessage`, `search_jobs.invoke(args)` | Python executes the model-selected call and returns the tool result. |
| Structured model output | `with_structured_output(schema, method="function_calling")` | Requests `ClarityAssessment`, `SearchPlan`, and `MarketBrief` as Pydantic objects. |
| LLM connection | `ChatOpenAI` pointed at the NIM OpenAI-compatible endpoint | Runs clarity, planning, tool selection, and brief generation. |

This build does **not** use `Send`, subgraphs, `ToolNode`, streaming, static
`interrupt_before` / `interrupt_after` breakpoints, or a durable checkpointer. Pausing is
explicit inside nodes, resume uses `Command` only for continuation rather than routing,
and the tool loop is implemented manually. Parallel `Send` processing and durable
checkpointing remain future work.
