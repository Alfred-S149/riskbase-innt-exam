-- Project reports: a Markdown report per project, generated from its screenings and then
-- edited by the team. Every save keeps the previous text as a version; a final report is
-- locked until it's reopened.

create type public.report_status as enum ('draft', 'final');

create table public.project_reports (
  id bigint generated always as identity primary key,
  project_id uuid not null unique references public.projects (id) on delete cascade,
  title text not null,
  markdown text not null default '',
  status public.report_status not null default 'draft',
  created_by uuid default auth.uid() references auth.users (id) on delete set null,
  updated_by uuid default auth.uid() references auth.users (id) on delete set null,
  finalized_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  finalized_at timestamptz
);

create index project_reports_created_by_idx on public.project_reports (created_by);
create index project_reports_updated_by_idx on public.project_reports (updated_by);
create index project_reports_finalized_by_idx on public.project_reports (finalized_by);

create table public.project_report_versions (
  id bigint generated always as identity primary key,
  report_id bigint not null references public.project_reports (id) on delete cascade,
  title text not null,
  markdown text not null,
  -- generated = built from the screenings; edited = saved by a person; restored = an older version brought back.
  source text not null check (source in ('generated', 'edited', 'restored')),
  created_by uuid default auth.uid() references auth.users (id) on delete set null,
  created_at timestamptz not null default now()
);

create index project_report_versions_report_id_idx on public.project_report_versions (report_id, created_at desc);
create index project_report_versions_created_by_idx on public.project_report_versions (created_by);

alter table public.project_reports enable row level security;
alter table public.project_report_versions enable row level security;
revoke all on public.project_reports, public.project_report_versions from anon;

create policy "members read reports" on public.project_reports
  for select to authenticated using (private.can_access_project(project_id));
create policy "members create reports" on public.project_reports
  for insert to authenticated with check (private.can_access_project(project_id));
create policy "members edit reports" on public.project_reports
  for update to authenticated
  using (private.can_access_project(project_id))
  with check (private.can_access_project(project_id));

create policy "members read report versions" on public.project_report_versions
  for select to authenticated
  using (exists (select 1 from public.project_reports r where r.id = report_id and private.can_access_project(r.project_id)));
create policy "members add report versions" on public.project_report_versions
  for insert to authenticated
  with check (exists (select 1 from public.project_reports r where r.id = report_id and private.can_access_project(r.project_id)));

-- Who changed it and when; a final report can't be edited until it's reopened.
create or replace function private.guard_project_report()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if old.status = 'final' and new.status = 'final'
     and (new.markdown is distinct from old.markdown or new.title is distinct from old.title) then
    raise exception 'The report is final. Reopen it to make changes.' using errcode = 'check_violation';
  end if;

  new.updated_at := now();
  new.updated_by := (select auth.uid());
  if new.status = 'final' and old.status <> 'final' then
    new.finalized_at := now();
    new.finalized_by := (select auth.uid());
  elsif new.status = 'draft' then
    new.finalized_at := null;
    new.finalized_by := null;
  end if;
  return new;
end;
$$;

revoke execute on function private.guard_project_report() from public, anon, authenticated;

create trigger guard_project_report
  before update on public.project_reports
  for each row execute function private.guard_project_report();
