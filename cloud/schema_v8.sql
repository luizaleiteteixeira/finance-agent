-- v8 (2026-11-13): what a product counts as (my father: "Rondelli presunto e mussarela" and two brands of
-- ham all count as "Presunto"). One row per product as the person sees it (no accents, upper case); every
-- receipt with that product, now and later, adds up under the group. Same rules: RLS forced, own rows only.
create table if not exists public.receipt_product_groups (
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  product    text not null check (length(product) between 1 and 80),
  grp        text not null check (length(grp) between 1 and 60),
  updated_at timestamptz not null default now(),
  primary key (user_id, product)
);
alter table public.receipt_product_groups enable row level security;
alter table public.receipt_product_groups force row level security;
revoke all on public.receipt_product_groups from anon, authenticated;
grant select, insert, update, delete on public.receipt_product_groups to authenticated;
create policy receipt_groups_select_own on public.receipt_product_groups for select to authenticated using ((select auth.uid()) = user_id);
create policy receipt_groups_insert_own on public.receipt_product_groups for insert to authenticated with check ((select auth.uid()) = user_id);
create policy receipt_groups_update_own on public.receipt_product_groups for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy receipt_groups_delete_own on public.receipt_product_groups for delete to authenticated using ((select auth.uid()) = user_id);
