-- Finance Agent (online demo): per-user tables with Row Level Security.
--
-- Everyone starts from the same synthetic persona (bundled with the app, read-only).
-- What a person DOES is theirs alone and lives here: decisions on transactions, memory rules,
-- next-action choices, and the questions they ask. Every row carries user_id, which defaults to
-- auth.uid() (the signed-in user's id from their verified JWT); the policies below compare the two,
-- so Postgres itself refuses to read or change another user's rows, even if the API had a bug.
-- The API holds no service key: it queries as the user, with the user's own token.

create table if not exists public.decisions (
  user_id    uuid        not null default auth.uid() references auth.users (id) on delete cascade,
  txn_id     text        not null,
  category   text        not null,
  decided_at timestamptz not null default now(),
  primary key (user_id, txn_id),
  constraint decisions_txn_id_shape  check (txn_id ~ '^[A-Za-z0-9_-]{1,40}$'),
  constraint decisions_category_shape check (category ~ '^[a-z_]{1,40}$')
);

create table if not exists public.user_state (
  user_id    uuid        primary key default auth.uid() references auth.users (id) on delete cascade,
  memory     jsonb       not null,
  actions    jsonb       not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  constraint user_state_memory_shape  check (jsonb_typeof(memory -> 'rules') = 'array'),
  constraint user_state_memory_size   check (pg_column_size(memory) < 200000),
  constraint user_state_actions_shape check (jsonb_typeof(actions) = 'object' and pg_column_size(actions) < 50000)
);

create table if not exists public.ask_log (
  id        bigint      generated always as identity primary key,
  user_id   uuid        not null default auth.uid() references auth.users (id) on delete cascade,
  asked_at  timestamptz not null default now(),
  question  text        not null,
  live      boolean     not null,
  constraint ask_log_question_length check (length(question) between 2 and 500)
);
create index if not exists ask_log_user_time on public.ask_log (user_id, asked_at desc);

-- Row Level Security: on and forced, one policy per operation, signed-in users only.
alter table public.decisions  enable row level security;
alter table public.user_state enable row level security;
alter table public.ask_log    enable row level security;
alter table public.decisions  force row level security;
alter table public.user_state force row level security;
alter table public.ask_log    force row level security;

-- Supabase grants everything on new public tables by default; start from nothing, then grant only what is needed.
revoke all on public.decisions, public.user_state, public.ask_log from anon, authenticated;
grant select, insert, update, delete on public.decisions, public.user_state to authenticated;
grant select, insert on public.ask_log to authenticated;

create policy decisions_select_own on public.decisions for select to authenticated using ((select auth.uid()) = user_id);
create policy decisions_insert_own on public.decisions for insert to authenticated with check ((select auth.uid()) = user_id);
create policy decisions_update_own on public.decisions for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy decisions_delete_own on public.decisions for delete to authenticated using ((select auth.uid()) = user_id);

create policy user_state_select_own on public.user_state for select to authenticated using ((select auth.uid()) = user_id);
create policy user_state_insert_own on public.user_state for insert to authenticated with check ((select auth.uid()) = user_id);
create policy user_state_update_own on public.user_state for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy user_state_delete_own on public.user_state for delete to authenticated using ((select auth.uid()) = user_id);

-- The question log is append-only: a user can read and add their own, never edit or delete.
create policy ask_log_select_own on public.ask_log for select to authenticated using ((select auth.uid()) = user_id);
create policy ask_log_insert_own on public.ask_log for insert to authenticated with check ((select auth.uid()) = user_id);
