# Shared agent plan

This is the part both the CLI and the future API reuse. The implementation lives in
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

The CLI proves the graph end to end. The API will expose the same graph over HTTP.

## Package layout

```text
server/agent/
  state.py       ScoutState and reducers
  models.py      Pydantic request, plan, posting, analysis, and brief models
  prompts.py     Clarity, plan, and brief prompts
  llm.py         NIM/OpenAI-compatible client, fallback, structured calls
  tools.py       Fake Adzuna-shaped search_jobs tool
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

The fake tool keeps the Adzuna-shaped signature:

```text
search_jobs(what, where, country, max_days_old, results_per_page, page)
```

It returns JSON string results with:

- deterministic postings per role family
- mixed locations and work modes
- missing salaries
- predicted salaries
- duplicate postings
- contract and full-time roles

The model calls the tool through `bind_tools`. If the model does not call it, the node
calls the same tool deterministically for up to three plan titles. This keeps the graph
working when tool selection fails, while still proving model tool calling when it works.

The real Adzuna tool will keep the same arguments and result shape, so the rest of the
graph should not need to change.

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

The model receives the analysis and the top postings, then returns `MarketBrief`.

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
a second run can load the first run's preferences. The API will need a shared process or
a durable Store before it can promise persistence.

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
