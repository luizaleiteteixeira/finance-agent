-- v4 (2026-11-10): any bank, not only Bank of America PDFs.
-- Uploads can now be CSV or OFX/QFX exports. Each user has their own accounts (my_accounts), and
-- every import is recorded in my_statements with the account it belongs to and whether it could be
-- reconciled (BofA PDFs and OFX files with a balance can; plain CSV exports cannot).
-- Same rules as before: user_id defaults to auth.uid(), RLS forced, own rows only, anon revoked.

create table if not exists public.my_accounts (
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  account_id  text not null check (account_id ~ '^[a-z0-9_]{1,40}$'),
  name        text not null check (length(name) between 1 and 80),
  type        text not null check (type in ('checking', 'savings', 'credit_card')),
  institution text not null default '' check (length(institution) <= 80),
  currency    text not null default 'USD' check (currency ~ '^[A-Z]{3}$'),
  created_at  timestamptz not null default now(),
  primary key (user_id, account_id)
);
alter table public.my_accounts enable row level security;
alter table public.my_accounts force row level security;
revoke all on public.my_accounts from anon, authenticated;
grant select, insert, update, delete on public.my_accounts to authenticated;
create policy my_accounts_select_own on public.my_accounts for select to authenticated using ((select auth.uid()) = user_id);
create policy my_accounts_insert_own on public.my_accounts for insert to authenticated with check ((select auth.uid()) = user_id);
create policy my_accounts_update_own on public.my_accounts for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy my_accounts_delete_own on public.my_accounts for delete to authenticated using ((select auth.uid()) = user_id);

-- Transactions may belong to any of the user's accounts.
alter table public.my_transactions drop constraint if exists my_transactions_account_id_check;
alter table public.my_transactions add constraint my_transactions_account_id_check check (account_id ~ '^[a-z0-9_]{1,40}$');
create index if not exists my_transactions_user_source on public.my_transactions (user_id, source);

-- Imports belong to an account; a plain CSV is recorded as not reconciled.
alter table public.my_statements add column if not exists account_id text;
update public.my_statements set account_id = case kind when 'checking' then 'bofa_checking'
  when 'savings' then 'bofa_savings' else 'bofa_visa' end where account_id is null;
alter table public.my_statements alter column account_id set not null;
alter table public.my_statements add constraint my_statements_account_id_check check (account_id ~ '^[a-z0-9_]{1,40}$');
alter table public.my_statements add column if not exists reconciled boolean not null default true;
alter table public.my_statements add column if not exists format text not null default 'bofa_pdf'
  check (format in ('bofa_pdf', 'ofx', 'csv'));
alter table public.my_statements drop constraint if exists my_statements_pkey;
alter table public.my_statements add primary key (user_id, account_id, period);
grant update on public.my_statements to authenticated;
create policy my_statements_update_own on public.my_statements for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- The BofA accounts of anyone who already uploaded, so old and new imports look the same.
insert into public.my_accounts (user_id, account_id, name, type, institution)
select distinct s.user_id, s.account_id,
       case s.kind when 'checking' then 'BofA Adv Plus Checking' when 'savings' then 'BofA Advantage Savings' else 'BofA Visa Signature' end,
       case s.kind when 'checking' then 'checking' when 'savings' then 'savings' else 'credit_card' end,
       'Bank of America'
from public.my_statements s
on conflict do nothing;

-- v5 (2026-11-10): US dollars and Brazilian reais. Each person sees one currency (the currency of their
-- first account); transactions in the other currency are converted at the Banco Central PTAX rate of
-- their own date, and the original amount, currency and rate are kept.
alter table public.my_transactions add column if not exists orig_amount numeric(14,2);
alter table public.my_transactions add column if not exists orig_currency text check (orig_currency is null or orig_currency ~ '^[A-Z]{3}$');
alter table public.my_transactions add column if not exists fx_rate numeric(12,6) check (fx_rate is null or (fx_rate > 0 and fx_rate < 100));
alter table public.user_state add column if not exists currency text check (currency is null or currency in ('USD', 'BRL'));
alter table public.my_accounts drop constraint if exists my_accounts_currency_check;
alter table public.my_accounts add constraint my_accounts_currency_check check (currency in ('USD', 'BRL'));
