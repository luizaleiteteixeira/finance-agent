-- v2 (2026-11-07): signed-in users can upload their own bank statements.
-- Each user now has two datasets: 'demo' (the shared synthetic persona) and 'mine' (their uploads).
-- Every new table follows the same rules as v1: user_id defaults to auth.uid(), RLS forced,
-- one own-rows policy per operation, anon revoked, nothing granted that is not needed.

-- Decisions, memory and plan are kept per dataset, so practising on the demo never touches real data.
alter table public.decisions  add column if not exists dataset text not null default 'demo';
alter table public.user_state add column if not exists dataset text not null default 'demo';
alter table public.user_state add column if not exists plan jsonb;
alter table public.decisions  drop constraint if exists decisions_pkey;
alter table public.decisions  add primary key (user_id, dataset, txn_id);
alter table public.user_state drop constraint if exists user_state_pkey;
alter table public.user_state add primary key (user_id, dataset);
alter table public.decisions  add constraint decisions_dataset_valid  check (dataset in ('demo', 'mine'));
alter table public.user_state add constraint user_state_dataset_valid check (dataset in ('demo', 'mine'));
alter table public.user_state add constraint user_state_plan_shape check (plan is null or (jsonb_typeof(plan) = 'object' and pg_column_size(plan) < 5000));

-- One row per uploaded statement: its printed totals, which must reconcile before anything is saved.
-- The PDF itself is never stored.
create table if not exists public.my_statements (
  user_id      uuid          not null default auth.uid() references auth.users (id) on delete cascade,
  kind         text          not null check (kind in ('checking', 'savings', 'card')),
  period       text          not null check (length(period) <= 40),
  source       text          not null check (length(source) <= 200),
  begin_amount numeric(14,2) not null,
  end_amount   numeric(14,2) not null,
  sum_amount   numeric(14,2) not null,
  n            integer       not null check (n between 0 and 2000),
  uploaded_at  timestamptz   not null default now(),
  primary key (user_id, kind, period),
  constraint my_statements_reconciles check (begin_amount + sum_amount = end_amount)
);

-- The transactions extracted from those statements, with the AI's category.
create table if not exists public.my_transactions (
  user_id     uuid          not null default auth.uid() references auth.users (id) on delete cascade,
  txn_id      text          not null check (txn_id ~ '^[A-Za-z0-9_-]{1,40}$'),
  account_id  text          not null check (account_id in ('bofa_checking', 'bofa_savings', 'bofa_visa')),
  date        date          not null,
  description text          not null check (length(description) <= 500),
  memo        text          not null default '' check (length(memo) <= 500),
  amount      numeric(14,2) not null,
  source      text          not null check (length(source) <= 200),
  category    text          not null default '' check (category ~ '^[a-z_]{0,40}$'),
  confidence  text          not null default 'low' check (confidence in ('high', 'medium', 'low')),
  reason      text          not null default '' check (length(reason) <= 1000),
  created_at  timestamptz   not null default now(),
  primary key (user_id, txn_id)
);
create index if not exists my_transactions_user_date on public.my_transactions (user_id, date);

-- Every model call the online app makes for a user (upload categorization, live questions).
-- Used for per-user daily limits and a whole-app daily spending cap.
create table if not exists public.usage (
  id       bigint       generated always as identity primary key,
  user_id  uuid         not null default auth.uid() references auth.users (id) on delete cascade,
  at       timestamptz  not null default now(),
  kind     text         not null check (kind in ('upload', 'ask')),
  cost_usd numeric(10,6) not null default 0 check (cost_usd >= 0 and cost_usd < 5)
);
create index if not exists usage_user_time on public.usage (user_id, at desc);

alter table public.my_statements   enable row level security;
alter table public.my_transactions enable row level security;
alter table public.usage           enable row level security;
alter table public.my_statements   force row level security;
alter table public.my_transactions force row level security;
alter table public.usage           force row level security;

revoke all on public.my_statements, public.my_transactions, public.usage from anon, authenticated;
grant select, insert, delete on public.my_statements to authenticated;
grant select, insert, update, delete on public.my_transactions to authenticated;
grant select, insert on public.usage to authenticated;

create policy my_statements_select_own on public.my_statements for select to authenticated using ((select auth.uid()) = user_id);
create policy my_statements_insert_own on public.my_statements for insert to authenticated with check ((select auth.uid()) = user_id);
create policy my_statements_delete_own on public.my_statements for delete to authenticated using ((select auth.uid()) = user_id);

create policy my_transactions_select_own on public.my_transactions for select to authenticated using ((select auth.uid()) = user_id);
create policy my_transactions_insert_own on public.my_transactions for insert to authenticated with check ((select auth.uid()) = user_id);
create policy my_transactions_update_own on public.my_transactions for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy my_transactions_delete_own on public.my_transactions for delete to authenticated using ((select auth.uid()) = user_id);

create policy usage_select_own on public.usage for select to authenticated using ((select auth.uid()) = user_id);
create policy usage_insert_own on public.usage for insert to authenticated with check ((select auth.uid()) = user_id);

-- The whole-app cap needs today's total across users. This returns ONE number and nothing else,
-- so no user can see anyone else's rows. security definer runs it as the owner; search_path is pinned.
create or replace function public.app_spend_today()
returns numeric
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(sum(cost_usd), 0) from public.usage where at >= date_trunc('day', now());
$$;
revoke all on function public.app_spend_today() from public, anon;
grant execute on function public.app_spend_today() to authenticated;

-- v3 (2026-11-07): each user's rules of thumb (config/rubric.json answers), kept with their own data.
alter table public.user_state add column if not exists rubric jsonb;
alter table public.user_state add constraint user_state_rubric_shape
  check (rubric is null or (jsonb_typeof(rubric) = 'object' and pg_column_size(rubric) < 4000));
