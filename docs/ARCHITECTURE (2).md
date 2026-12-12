# Architecture: Talent Market Scout Agent

This is the planned design. Update it whenever the code differs.

## 1. System

```mermaid
flowchart LR
    U[User] --> R[React app]
    R -->|HTTP JSON| F[FastAPI]
    F --> G[LangGraph agent]
    G --> L[Gemini]
    G -->|search_jobs tool| A[Adzuna API]
    G --> M[(MemorySaver checkpoints)]
    C[CLI] --> G
```

The CLI and the API use the same graph. React never sees API keys.

## 2. Graph

```mermaid
flowchart TD
    S([START]) --> I[intake] --> Q[assess_request]
    Q -->|unclear| H[ask_user: interrupt]
    H --> Q
    Q -->|clear| P[plan_search]
    P --> SA[search_agent]
    SA <--> T[tools]
    SA --> D[collect_and_dedupe]
    D -->|too few, retries under 2| B[broaden_search]
    B --> SA
    D -->|enough or retries used| AB[analyse_batch x N via Send]
    AB --> MC[merge_and_compute]
    MC --> W[write_brief] --> RD[render] --> E([END])
```

The optional `approve_plan` pause goes between `plan_search` and `search_agent` if added later.

## 3. Who does what

| Job | Done by | Why |
|---|---|---|
| Judge if a request is clear | LLM | Needs language understanding |
| Choose search arguments | LLM with tool calling | Required by the task |
| Routing, retry limit, call limit | Code | Predictable and testable |
| Extract skills per posting | LLM | Unstructured text |
| Counts, salary figures, confidence, outlook | Code | Every number must be traceable |
| Summary and finding wording | LLM | Readable text |

## 4. Pause and resume

```mermaid
sequenceDiagram
    participant R as React
    participant F as FastAPI
    participant G as Graph
    R->>F: POST /runs
    F->>G: invoke(request, thread_id)
    G-->>F: interrupt(questions)
    F-->>R: needs_input, thread_id
    R->>F: POST /runs/{thread_id}/resume
    F->>G: Command(resume=answers)
    G-->>F: finished state
    F-->>R: done, brief
```

The checkpointer saves state under `thread_id`. On resume, the paused node runs again from its start, so nothing costly happens before `interrupt()`.

## 5. Data flow

Raw Adzuna results → cleaned `Posting` (id, title, company, location, description, created, salary_min, salary_max, salary_is_predicted, url) → deduplicated list → skills per batch → computed stats → `Brief` (Pydantic) → JSON and Markdown.

## 6. Failures

| Failure | Response |
|---|---|
| 429, timeout, 5xx | Backoff and retry, then continue with fetched data |
| Bad LLM output | Retry, fallback model, then skip the batch |
| Too few postings | Broaden at most twice, then report it |
| No disclosed salary | Report "insufficient data" |
| Unknown `thread_id` | API returns 404 and the UI asks to start again |

Skipped work is always listed in the run notes. If nothing at all could be fetched, the run ends with a clear error instead of a brief.

## 7. Known limitations

- Adzuna descriptions are short snippets as far as I know, so some skills will be missed. Check this on real data.
- Job postings show demand, not how many candidates exist.
- Country coverage and salary disclosure vary.
- Paused runs are lost if the server restarts.
