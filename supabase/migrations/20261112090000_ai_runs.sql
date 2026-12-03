-- AI screening runs (FastAPI service in api/).
--
-- A run extracts findings from a project's documents for one screening. Every run keeps its
-- own observations and evidence, so earlier AI output stays available as history; what the
-- app shows is the latest successful run. Imported observations (before runs existed) have
-- no run and count until the first run succeeds.

-- ─── Runs ────────────────────────────────────────────────────────────────────

create type public.run_status as enum ('queued', 'running', 'succeeded', 'failed');

create table public.screening_runs (
  id bigint generated always as identity primary key,
  screening_id bigint not null references public.screenings (id) on delete cascade,
  status public.run_status not null default 'queued',
  model text not null,
  prompt_version text not null,
  -- sha256 of the compiled extraction schema: which version of the template was used.
  template_hash text,
  language text not null,
  -- { "done": 3, "total": 7, "step": "extract" }
  progress jsonb not null default '{}'::jsonb,
  input_tokens integer,
  output_tokens integer,
  -- Verification summary, e.g. { "quotes": 41, "verified": 38, "dropped": 3, "facts_cleared": 1 }
  stats jsonb not null default '{}'::jsonb,
  error text,
  triggered_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz
);

create index screening_runs_screening_id_idx on public.screening_runs (screening_id, created_at desc);
create index screening_runs_triggered_by_idx on public.screening_runs (triggered_by);

-- At most one active run per screening.
create unique index screening_runs_one_active_idx on public.screening_runs (screening_id)
  where status in ('queued', 'running');

alter table public.screening_runs enable row level security;
revoke all on public.screening_runs from anon;

-- Members see runs; only the backend (service role) starts and updates them.
create policy "members read runs" on public.screening_runs
  for select to authenticated using (private.can_access_screening(screening_id));

-- ─── Link AI output to its run ──────────────────────────────────────────────

alter table public.observations add column run_id bigint references public.screening_runs (id) on delete cascade;
create index observations_run_id_idx on public.observations (run_id);

alter table public.evidence
  add column run_id bigint references public.screening_runs (id) on delete cascade,
  -- Set by the backend's quote check against the PDF text: true = found on that page,
  -- false = could not be checked (e.g. a scanned page without a text layer).
  add column verified boolean,
  add column match_score real;
create index evidence_run_id_idx on public.evidence (run_id);

-- A citation without its document points nowhere (and would violate evidence_points_somewhere),
-- so evidence goes with the document when a document is deleted.
alter table public.evidence drop constraint evidence_document_id_fkey;
alter table public.evidence
  add constraint evidence_document_id_fkey foreign key (document_id) references public.documents (id) on delete cascade;

-- The run whose AI output is current, per screening: the latest one that succeeded.
create view public.screening_current_runs
with (security_invoker = true) as
select distinct on (r.screening_id) r.screening_id, r.id as run_id, r.finished_at
from public.screening_runs r
where r.status = 'succeeded'
order by r.screening_id, r.finished_at desc nulls last, r.id desc;

revoke all on public.screening_current_runs from anon;

-- One AI proposal per criterion, from the current run (or the imported observations when
-- no run has succeeded yet).
create or replace view public.screening_field_results
with (security_invoker = true) as
select
  o.screening_id,
  o.schema_field_id,
  bool_and(coalesce(o.is_gap, false)) as is_gap,
  round(avg(o.score_impact) filter (where not coalesce(o.is_gap, false)))::smallint as ai_score,
  round(avg(o.confidence) filter (where not coalesce(o.is_gap, false)), 2) as confidence,
  string_agg(o.observation_description, ' ' order by o.confidence desc nulls last)
    filter (where not coalesce(o.is_gap, false)) as finding,
  string_agg(o.gap_description, ' ') filter (where coalesce(o.is_gap, false)) as gap_note,
  count(*)::integer as observation_count
from public.observations o
left join public.screening_current_runs cr on cr.screening_id = o.screening_id
where o.screening_id is not null
  and o.schema_field_id is not null
  and o.run_id is not distinct from cr.run_id
group by o.screening_id, o.schema_field_id;

revoke all on public.screening_field_results from anon;

-- ─── OpenAI file cache ──────────────────────────────────────────────────────
-- A document is uploaded to the AI provider once and reused by later runs, as long as the
-- file is unchanged (sha256). Backend-only: never exposed to the app.

create table public.document_ai_files (
  document_id bigint not null references public.documents (id) on delete cascade,
  provider text not null default 'openai',
  file_id text not null,
  sha256 text not null,
  uploaded_at timestamptz not null default now(),
  primary key (document_id, provider)
);

alter table public.document_ai_files enable row level security;
revoke all on public.document_ai_files from anon, authenticated;

-- ─── Output language per template ───────────────────────────────────────────

alter table public.schema_templates
  add column output_language text not null default 'da'
  check (output_language in ('da', 'en'));
