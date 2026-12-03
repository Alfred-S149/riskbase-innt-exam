-- Locked criteria: AI re-runs skip them and keep their current AI result.
--
-- A criterion counts as locked for a run when the team reviewed it (any review except
-- "follow_up"; reopening the review unlocks it) or when someone locked it explicitly here.

create table public.field_locks (
  screening_id bigint not null references public.screenings (id) on delete cascade,
  schema_field_id bigint not null references public.schema_field (id) on delete cascade,
  locked_by uuid default auth.uid() references auth.users (id) on delete set null,
  locked_at timestamptz not null default now(),
  primary key (screening_id, schema_field_id)
);

create index field_locks_schema_field_id_idx on public.field_locks (schema_field_id);
create index field_locks_locked_by_idx on public.field_locks (locked_by);

alter table public.field_locks enable row level security;
revoke all on public.field_locks from anon;

create policy "members read locks" on public.field_locks
  for select to authenticated using (private.can_access_screening(screening_id));
create policy "members lock" on public.field_locks
  for insert to authenticated with check (private.can_access_screening(screening_id));
create policy "members unlock" on public.field_locks
  for delete to authenticated using (private.can_access_screening(screening_id));

-- Locking and unlocking show up in the criterion's history.
alter type public.review_event_type add value if not exists 'locked';
alter type public.review_event_type add value if not exists 'unlocked';

create or replace function private.log_field_lock()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if tg_op = 'INSERT' then
    insert into public.field_review_events (screening_id, schema_field_id, type, actor)
    values (new.screening_id, new.schema_field_id, 'locked', (select auth.uid()));
    return new;
  end if;
  -- When the screening or criterion itself is being deleted (cascade), there's no history to keep.
  if exists (select 1 from public.screenings where id = old.screening_id)
     and exists (select 1 from public.schema_field where id = old.schema_field_id) then
    insert into public.field_review_events (screening_id, schema_field_id, type, actor)
    values (old.screening_id, old.schema_field_id, 'unlocked', (select auth.uid()));
  end if;
  return old;
end;
$$;

revoke execute on function private.log_field_lock() from public, anon, authenticated;

create trigger log_field_lock
  after insert or delete on public.field_locks
  for each row execute function private.log_field_lock();

-- AI output copied unchanged into a new run because the criterion was locked.
alter table public.observations add column carried_over boolean not null default false;
