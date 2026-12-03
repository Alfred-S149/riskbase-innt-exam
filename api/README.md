# Riskbase API

FastAPI service that runs AI screenings: a project's PDFs and a template's criteria become
findings, scores, key facts and verbatim sources, saved to Supabase for human review in Compare.

## Structure

```
src/riskbase_api/
├── main.py            app wiring: lifespan (pool, clients), routers, error handling
├── core/              config, database pool, auth (current user), user-facing errors
├── clients/           adapters for OpenAI and Supabase, created once and injected
├── screenings/        the runs API: router → service → repository (all SQL lives here)
└── extraction/        the AI engine, free of HTTP and SQL
    ├── models.py      domain types (Criterion, Screening, CriterionResult, …)
    ├── compiler.py    template → Pydantic models for structured output
    ├── extract.py     step 1: evidence, status and key facts from the PDFs
    ├── matching.py    finding quotes, numbers and dates in PDF text (no AI)
    ├── verify.py      step 2: check the model's output against the PDFs
    ├── assess.py      step 3: scores from verified evidence only
    ├── pipeline.py    runs the steps; gets its store, AI and document source injected
    ├── ports.py       the interfaces the pipeline depends on
    └── prompts/       versioned system prompts
```

## Accuracy safeguards

1. Structured output from the template: the model can only cite the project's own documents
   and pick allowed values; every key fact may be null ("not stated").
2. Evidence before conclusions in the schema; scoring is a separate step.
3. Deterministic verification: quotes must occur in the PDF text (pages are corrected,
   invented quotes dropped), numbers and dates in facts must appear in a verified quote,
   and "found" without verified evidence becomes a gap for review.
4. Confidence is computed from verification, not taken from the model.
5. Prompt version and template hash are stored on every run; `evals/` measures agreement
   with reviewers.

## Run locally

```bash
cp .env.example .env     # keys from `supabase status`, plus your OpenAI key and model
uv sync
bun run api:dev          # from the repo root: http://127.0.0.1:8000, docs at /docs
```

The web app calls it through `RISKBASE_API_URL` (see `apps/web/.env.development.local`).

## Quality

```bash
bun run api:test         # unit, API and pipeline tests (the last against the local database)
bun run api:lint         # ruff lint + format check
bun run api:eval         # AI vs. reviewer agreement and citation verification
```

On macOS with the repo in an iCloud-synced folder, Python may skip the editable install
(hidden `.pth` file), so the scripts put `src` on the path explicitly.
