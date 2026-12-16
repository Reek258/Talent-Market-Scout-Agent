# Workflow: Talent Market Scout (as built)

This reflects the **actual code** in `backend/src`, not the original plan. For the
planned design see `ARCHITECTURE (2).md`.

## 1. Graph (as built)

```mermaid
flowchart TD
    S([START]) --> I[intake] --> Q[assess_request]
    Q -->|needs_clarification| H[ask_user: interrupt]
    H -->|Command resume| Q
    Q -->|clear| P[plan_search]
    P --> SA[search_agent]
    SA -->|has tool calls and < MAX_SEARCH_CALLS| T[tools: search_jobs -> Adzuna]
    T --> SA
    SA -->|done / call cap| D[collect_and_dedupe]
    D -->|too few and retries < 2| B[broaden_search]
    B --> SA
    D -->|enough or retries used| PB[prepare_batches]
    PB -->|Send per 40 postings| AB[analyse_batch x N]
    AB --> MC[merge_and_compute]
    MC --> WB[write_brief]
    WB --> RD[render]
    RD --> E[end_node] --> Z([END])
```

Wiring: `backend/src/graph.py`.

Both routing decisions are conditional edges:
- `assess_request` → `route_after_assess` (`src/nodes/intake.py`)
- `collect_and_dedupe` → `route_after_collect` (`src/nodes/search.py`)

## 2. Who does what

| Step | Node | LLM? | Purpose |
|---|---|---|---|
| 1 | `intake` | no | Fill defaults, reset counters |
| 2 | `assess_request` | yes (structured) | Clear? questions? normalized request |
| 3 | `ask_user` | no | `interrupt()` pause; store answer |
| 4 | `plan_search` | no | Role/location/country/date plan |
| 5 | `search_agent` ⇄ `tools` | yes (tool calling) | Model picks `search_jobs` args; Adzuna fetch |
| 6 | `collect_and_dedupe` | no | Dedupe + relevance filter |
| 7 | `broaden_search` | no | Retry 1 variants, retry 2 widen location |
| 8 | `analyse_batch` × N | yes (structured) | Extract skills per posting, in parallel |
| 9 | `merge_and_compute` | no | All stats (demand, salary, skills, confidence, outlook) |
| 10 | `write_brief` | yes (wording) | Summary/insights text; numbers from stats; number check |
| 11 | `render` | no | Brief → Markdown |

## 3. State (`src/state.py`)

- Scalar: `request`, `country_code`, `plan`, `total_available`, `retry_count`,
  `clarify_rounds`, `stats`, `brief`, `markdown`, `status`.
- Append reducers (`add`): `clarifications`, `batch_results`, `assumptions`, `errors`.
- `messages`: `add_messages` (LangGraph). Reset between broaden passes with
  `RemoveMessage(REMOVE_ALL_MESSAGES)`.

## 4. Pause / resume

```mermaid
sequenceDiagram
    participant C as CLI / API
    participant G as Graph
    participant M as MemorySaver
    C->>G: invoke(request, thread_id)
    G->>M: checkpoint state
    G-->>C: interrupt(questions)
    C->>G: Command(resume={answer})
    G->>M: load state (same thread_id)
    G-->>C: ... continues to END (brief, markdown)
```

Nothing costly runs before `interrupt()` in `ask_user`, because the node re-runs
from its start on resume.

## 5. Concrete run trace

Role `Data Analyst`, location `Bangalore`. Postings/LLM are mocked by the test
harness (`backend/tests/fakes.py`) so the run is repeatable; the graph logic is
the real one. The live Adzuna check (Phase 1) reported `total_available ≈ 636`.

```
STATUS:  done
PLAN:    role_queries=['Data Analyst'], location='Bangalore',
         country_code='in', max_days_old=30, target_count=200
RETRY:   None (>= 30 relevant postings → no broaden)
TOTAL:   636 available, 40 fetched, 40 relevant
BATCHES: 1  sizes=[40]
OUTLOOK: Competitive (rule: competitive_employer_count)
SALARY:  ok  median=595000 INR  band=497500–692500 INR
SKILLS:  SQL (40), Python (40)
NOTES:   "Collected 40 raw postings, 40 after dedupe, 40 relevant (0 filtered)."
         "Prepared 1 analysis batch(es) of up to 40."
ERRORS:  none
BRIEF:   "# Data Analyst, Bangalore"
         "**Competitive**: 40 different employers are hiring..."
```

### What the same run looks like in the ambiguous case
Input `Engineer, Texas` → `assess_request` returns `is_clear=false` with
questions → `ask_user` interrupts → CLI/API resumes with
`software engineer, Austin` → `assess_request` clears → continues to search →
brief. If the answer is vague twice, the graph force-clears after 2 rounds and
records `"Request was still vague after max clarification rounds..."` in
assumptions.

## 6. Failure handling

| Failure | Behaviour |
|---|---|
| 429 / 5xx / timeout / bad JSON | Retry ×3 with exponential backoff, then tool returns an error artifact; run continues and records the error |
| Malformed skill-extraction output | Retry → fallback model → skip batch (ids kept) and record error |
| Too few postings | Broaden at most twice (variants, then wider location), then continue and report |
| No disclosed salary | `insufficient_data`, null band, "Not enough postings state pay" |
| LLM wording with numbers not in stats | Rejected; deterministic fallback summary used |

Skipped/failed work is always listed in `run_notes.errors` / assumptions and
shown in the Markdown "Run notes" section.
