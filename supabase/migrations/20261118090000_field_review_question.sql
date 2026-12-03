-- A criterion is written twice: once for the AI (extraction_description) and once for the
-- people reviewing it. The review question is what a reviewer reads in the screening editor,
-- e.g. "Er der en gældende lokalplan for området?", with an optional hint on where to look.
alter table public.schema_field
  add column review_question text check (char_length(review_question) <= 300),
  add column review_hint text check (char_length(review_hint) <= 1000);

comment on column public.schema_field.review_question is 'The criterion as a plain question for human reviewers.';
comment on column public.schema_field.review_hint is 'Optional guidance for reviewers: where to look, what counts as an answer.';
