-- v6 (2026-11-12): receipts (notas fiscais), from my father's second idea.
-- A photo is read by the AI and checked by code; the photo itself is never stored, only what was read:
-- the store, the date, each product and its price. Same rules as every table: user_id defaults to
-- auth.uid(), RLS forced, own rows only, anon revoked. No column can hold a CPF or a card number.

create table if not exists public.receipts (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  store       text not null check (length(store) between 1 and 60),
  date        date,
  currency    text not null check (currency ~ '^[A-Z]{3}$'),
  total       numeric(12,2),
  discount    numeric(12,2) not null default 0,
  tax         numeric(12,2) not null default 0,
  items       jsonb not null check (jsonb_typeof(items) = 'array' and pg_column_size(items) < 40000),
  checked     boolean not null default false,
  note        text check (note is null or length(note) <= 200),
  created_at  timestamptz not null default now()
);
create index if not exists receipts_user_date on public.receipts (user_id, date);
alter table public.receipts enable row level security;
alter table public.receipts force row level security;
revoke all on public.receipts from anon, authenticated;
grant select, insert, delete on public.receipts to authenticated;
create policy receipts_select_own on public.receipts for select to authenticated using ((select auth.uid()) = user_id);
create policy receipts_insert_own on public.receipts for insert to authenticated with check ((select auth.uid()) = user_id);
create policy receipts_delete_own on public.receipts for delete to authenticated using ((select auth.uid()) = user_id);

-- Reading a receipt is a model call: it counts toward the per-person limits and the app's daily budget.
alter table public.usage drop constraint if exists usage_kind_check;
alter table public.usage add constraint usage_kind_check check (kind in ('upload', 'ask', 'receipt'));
