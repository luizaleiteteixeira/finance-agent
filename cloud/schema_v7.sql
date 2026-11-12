-- v7 (2026-11-12): editing receipts, and store names the app learns.
-- A person can correct what was read (store, date, products, total); the code re-checks the arithmetic.
-- Renaming a store is remembered per person (receipt_store_names): the same name as read on later receipts
-- gets the person's name. store_read keeps what the AI read, so a rename can be applied to all of them.
alter table public.receipts add column if not exists store_read text check (store_read is null or length(store_read) <= 60);
update public.receipts set store_read = store where store_read is null;
grant update on public.receipts to authenticated;
create policy receipts_update_own on public.receipts for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

create table if not exists public.receipt_store_names (
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  read_name  text not null check (length(read_name) between 1 and 60),
  name       text not null check (length(name) between 1 and 60),
  updated_at timestamptz not null default now(),
  primary key (user_id, read_name)
);
alter table public.receipt_store_names enable row level security;
alter table public.receipt_store_names force row level security;
revoke all on public.receipt_store_names from anon, authenticated;
grant select, insert, update, delete on public.receipt_store_names to authenticated;
create policy receipt_names_select_own on public.receipt_store_names for select to authenticated using ((select auth.uid()) = user_id);
create policy receipt_names_insert_own on public.receipt_store_names for insert to authenticated with check ((select auth.uid()) = user_id);
create policy receipt_names_update_own on public.receipt_store_names for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy receipt_names_delete_own on public.receipt_store_names for delete to authenticated using ((select auth.uid()) = user_id);

-- Product names the person corrected: the same text read on a later receipt gets the person's name.
create table if not exists public.receipt_item_names (
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  read_name  text not null check (length(read_name) between 1 and 80),
  name       text not null check (length(name) between 1 and 80),
  updated_at timestamptz not null default now(),
  primary key (user_id, read_name)
);
alter table public.receipt_item_names enable row level security;
alter table public.receipt_item_names force row level security;
revoke all on public.receipt_item_names from anon, authenticated;
grant select, insert, update, delete on public.receipt_item_names to authenticated;
create policy receipt_items_select_own on public.receipt_item_names for select to authenticated using ((select auth.uid()) = user_id);
create policy receipt_items_insert_own on public.receipt_item_names for insert to authenticated with check ((select auth.uid()) = user_id);
create policy receipt_items_update_own on public.receipt_item_names for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy receipt_items_delete_own on public.receipt_item_names for delete to authenticated using ((select auth.uid()) = user_id);
