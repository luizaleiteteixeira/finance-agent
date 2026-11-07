-- Proof that Row Level Security keeps users apart, run inside the real Supabase database.
-- Creates two throwaway users (A and B), acts as each one exactly the way the Data API does
-- (role "authenticated" + the JWT's claims), records what each could see or change, then
-- ROLLS BACK so nothing is left behind. Expected: every "b_*" line is 0 or "blocked".
begin;
insert into auth.users (id, email, aud, role) values
  ('aaaaaaaa-0000-4000-8000-000000000001', 'rls-proof-a@example.test', 'authenticated', 'authenticated'),
  ('aaaaaaaa-0000-4000-8000-000000000002', 'rls-proof-b@example.test', 'authenticated', 'authenticated');

set local role authenticated;

-- User A writes a decision, their memory, and a question.
select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-0000-4000-8000-000000000001","role":"authenticated"}', true);
insert into public.decisions (txn_id, category) values ('t_proof', 'groceries');
insert into public.user_state (memory) values ('{"rules":[{"id":"user_1","match":"^A ONLY","category":"social"}]}');
insert into public.ask_log (question, live) values ('A private question', false);
select set_config('proof.a_sees_own_decisions', (select count(*) from public.decisions)::text, true);

-- User B tries to read, change, delete, and forge A's rows.
select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-0000-4000-8000-000000000002","role":"authenticated"}', true);
select set_config('proof.b_sees_decisions', (select count(*) from public.decisions)::text, true);
select set_config('proof.b_sees_memory', (select count(*) from public.user_state)::text, true);
select set_config('proof.b_sees_questions', (select count(*) from public.ask_log)::text, true);
with u as (update public.decisions set category = 'travel' returning 1)
  select set_config('proof.b_updates_decisions', (select count(*) from u)::text, true);
with d as (delete from public.user_state returning 1)
  select set_config('proof.b_deletes_memory', (select count(*) from d)::text, true);
do $$ begin
  insert into public.decisions (user_id, txn_id, category) values ('aaaaaaaa-0000-4000-8000-000000000001', 't_forged', 'travel');
  perform set_config('proof.b_inserts_row_as_a', 'ALLOWED', true);
exception when insufficient_privilege then
  perform set_config('proof.b_inserts_row_as_a', 'blocked: ' || sqlerrm, true);
end $$;

-- A again: their data is intact, and their question log cannot be edited (append-only).
select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-0000-4000-8000-000000000001","role":"authenticated"}', true);
select set_config('proof.a_after', (select string_agg(category, ',') from public.decisions) || ' / ' ||
  (select count(*) from public.user_state)::text || ' memory row', true);
do $$ begin
  update public.ask_log set question = 'rewritten';
  perform set_config('proof.a_edits_question_log', 'ALLOWED', true);
exception when insufficient_privilege then
  perform set_config('proof.a_edits_question_log', 'blocked: ' || sqlerrm, true);
end $$;

-- Signed out (anon key, no user): no access at all.
set local role anon;
do $$ begin
  perform count(*) from public.decisions;
  perform set_config('proof.anon_reads_decisions', 'ALLOWED', true);
exception when insufficient_privilege then
  perform set_config('proof.anon_reads_decisions', 'blocked: ' || sqlerrm, true);
end $$;

reset role;
select current_setting('proof.a_sees_own_decisions') as a_sees_own_decisions,
       current_setting('proof.b_sees_decisions')     as b_sees_decisions,
       current_setting('proof.b_sees_memory')        as b_sees_memory,
       current_setting('proof.b_sees_questions')     as b_sees_questions,
       current_setting('proof.b_updates_decisions')  as b_updates_decisions,
       current_setting('proof.b_deletes_memory')     as b_deletes_memory,
       current_setting('proof.b_inserts_row_as_a')   as b_inserts_row_as_a,
       current_setting('proof.a_after')              as a_after,
       current_setting('proof.a_edits_question_log') as a_edits_question_log,
       current_setting('proof.anon_reads_decisions') as anon_reads_decisions;
rollback;
