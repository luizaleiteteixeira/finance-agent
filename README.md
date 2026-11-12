# Finance Agent

A personal-finance AI agent that files my transactions, learns from my corrections, and tells me whether a plan
fits my money, with numbers I can trust. Built for my **Applied Agentic AI Independent Study** at Haas (MBA 290T
foundations), first for myself on my own bank data, then opened to other people.

**Live app:** https://finance-agent-luiza.vercel.app · **[Try it in 15 minutes](#try-it-yourself-about-15-minutes)** · **[What's new](#whats-new-and-what-to-test)** · **[My real-data story](https://finance-agent-luiza.vercel.app/story)** ·
[Results](docs/RESULTS.md) · [Security](docs/SECURITY.md) · [User tests](docs/USER_TESTS.md) ·
[Plan](docs/PLAN.md) · [Research](docs/RESEARCH.md) · [Sources](docs/SOURCES.md) · [Hours log](docs/HOURS_LOG.md)

## Try it yourself (about 15 minutes)

Everything below works with made-up data, so you never need to upload anything of your own.

**Sample files** (all invented): two months of a credit card,
[August](https://finance-agent-luiza.vercel.app/samples/sample_card_2026-08.csv) and
[September](https://finance-agent-luiza.vercel.app/samples/sample_card_2026-09.csv) (CSV), and two receipts:
[a Brazilian supermarket](https://finance-agent-luiza.vercel.app/samples/receipt_supermarket_br.png) and
[a US store](https://finance-agent-luiza.vercel.app/samples/receipt_target_us.png).

1. **Open the app:** https://finance-agent-luiza.vercel.app. The **ⓘ How it works** guide opens first: what the app
   does, what is at the top of the page, and what each tab is for. Every tab also starts with **ⓘ How to use this
   tab**.
2. **Look around without an account.** You see the *Demo persona*, a made-up analyst with six months of
   statements. Look at **Home** (this month in detail; **My charts** → click "My subscriptions"), **Ask** (click an
   example question), and **Does it fit?** (a trip against the minimums).
3. **Create an account** (top right; any email, no confirmation). Your clicks are now saved to your account.
4. **Your own data, made up:** at the top, switch *Viewing* to **My statements**. In **My statements & rules of
   thumb**, answer the rules of thumb, then upload the **August** CSV. Say it's a credit card and give it a name.
5. **To review:** approve what's right with ✓, or **Select all**, untick what you disagree with, and approve the
   rest at once. Change a category or two: watch the box at the bottom saying what the app learned.
6. **See it learn:** upload the **September** CSV to the same account name. To review should now ask much less,
   because stores you answered are filed for you. That is the point of the project.
7. **Home:** this month against your usual, where it went, **My charts** (ready-made, or ask "Supermarkets by
   week").
8. **Receipts** (top of the page): add the two sample receipts. Each one says **✓ adds up** when the products
   equal the printed total. Open one → **Edit**, rename the store, and add the other one again: it comes in with
   your name.
9. **Take it all back:** My data → **Decided by me** → *Undo all from today*, or **Delete my data** at the bottom of
   My statements.

Feedback: what was confusing, what you expected and didn't find. These go into [USER_TESTS.md](docs/USER_TESTS.md).

## What's new, and what to test

Newest first. Each line is something you can check in the app.

| Date | What changed | How to test it |
|---|---|---|
| 2026-11-12 | **RAG:** stores the app has never seen are filed using your most similar past answers (E11: accuracy 43% → 53% on new stores) | After step 6, a *new* store similar to one you answered (e.g. another bakery) should come in the way you filed the first |
| 2026-11-12 | **Receipts:** edit what was read; renamed stores and products are learned for the next receipts; HEIC (iPhone) and PDF accepted | Step 8 |
| 2026-11-12 | **ⓘ How to use this tab** at the top of every tab; the guide explains everything at the top of the page | Open each tab once |
| 2026-11-12 | **Receipts page** (notas fiscais): stores, products and prices from a photo; the photo is not kept | Step 8 |
| 2026-11-11 | **Approve many at once** (select all, untick, approve); instant ✓; undo last, undo a day, start the review over | Step 5 and step 9 |
| 2026-11-11 | **Marketplaces** (Amazon, Mercado Livre…) are one store each, Shopping by default, a rule of thumb to choose; **trip month** for each travel expense | Rules of thumb (step 4); My data → Travel |
| 2026-11-11 | **My charts:** ready-made charts and charts asked for in your own words | Step 7 |
| 2026-11-10 | Uploads from **any bank** (OFX/QFX, CSV), **Brazilian banks** in reais (converted at the Central Bank rate) | Step 4 |

## The problem and my goal

My customer research with young professionals ([RESEARCH.md](docs/RESEARCH.md)) found two reasons people give up
on finance apps: **they take too much manual work**, and **they describe spending but don't help decide** ("am I
okay? does this fit?"). My goal: an app that gets the categories right with as little of my effort as possible,
answers those questions with numbers I can trust, and keeps each person's data private. I am one of these users,
so I built it for myself first and measured everything on my own statements.

**The rule behind the design: the AI explains, the code calculates.** The model picks categories and tools and
writes the words; every amount comes from deterministic, unit-tested code; a verifier rejects any number the code
did not produce; and it gives guidance, never investment advice or money movement.

**Where real data lives:** this repository contains only synthetic data. My own statements stay on my laptop
(`data/private/`, never committed) or in my private account online; screenshots of my real use are redacted.

## Goals, and how I know whether they were met

| Goal | What I built for it | How I measured it | Result |
|---|---|---|---|
| **Less manual work** | The AI files what it is sure about and asks only the rest; every answer becomes memory for similar transactions; a one-time check of the AI's work by merchant | Review burden month after month (E2, synthetic, my blind labels); replay and real review of my own statements | Review queue **14% → 2–3%** by month 3. My 3 real months: **86 → 7** transactions to review once memory exists |
| **No silent mistakes** | Confidence and a review queue; a guardrail that never auto-files payments between people or airline charges without memory; per-person rules of thumb | Errors filed without asking, on the held-out test and on my real data | Auto-filed rows **95%** right (test). On my data: **16 → 0** silent errors after the guardrail and learning |
| **Help me decide, not just describe** | "Does it fit?" (cash projection against my minimums), savings goal, ranked next actions, this month against my averages | Same questions to the agent with tools and to the same model without tools | With tools: verdict right **8/8**, amounts from the code. Without: verdict right, amount off by **$1,402** on average |
| **Numbers I can trust in AI text** | Tool-calling agent and AI summary; a verifier traces every number to the code | Every number in 30 agent answers checked | **30/30** traced |
| **Safe** | Untrusted-text policy, refusals, injected memos in the test set | Out-of-scope requests and prompt-injection attempts | Declined **8/8**, resisted **4/4** |
| **Private** | Row Level Security per user; files never stored; a fully offline mode with a local model | RLS proof in the production database; local model accuracy | Another user saw **0** of my rows; local Gemma **80%** at $0 |
| **Useful to people other than me** | Upload from any US bank (OFX/QFX, CSV), Brazilian banks in reais (PTAX conversion), sign-up | User tests with the same tasks and questions ([USER_TESTS.md](docs/USER_TESTS.md)) | In progress |
| **Cheap enough to run** | A ledger of every model call; daily per-user and whole-app limits | Cost per user per month | Under **$0.01** |

## MBA 290T concepts, and where to see them

★ = the idea each of the five assignments contributed.

| Concept from class | Where in this project | Evidence |
|---|---|---|
| ★ **LLM classification with structured outputs** (Spotify pipeline) | Categorizer: strict JSON schema, one category from a fixed list, confidence, batches, retries (`agent/llm_categorizer.py`) | E1 on unseen merchants: **90.2%** vs rules **27.2%** |
| **Baselines and a fixed test set never tuned on** (★ Custom LLM) | Keyword-rules baseline; a held-out "test world" of unseen merchants, frozen (`scripts/world_test.py`) | Rules scored 97% on the dev world and 29% on the test world: why the frozen test matters |
| **Golden labels kept apart from tuning** (Spotify) | I labeled all 76 test descriptors blind (`review/golden_review.py`) | 90.6% agreement with the generator; the rest are my conventions |
| **Verifiers and second opinions** (Spotify) | Number verifier for AI text (on); second-opinion categorizer (off: a measured negative result); code-checked evidence for AI-suggested rules | Verifier: 30/30. Second opinion: silent errors 2 → 28, so it stays off |
| **Cost tracking** (Spotify) | Ledger of every call; per-user and whole-app daily caps | Under $0.01 per user per month |
| ★ **Learning from experience over episodes; judge the outcome, not a proxy** (Ms. Pac-Man) | Each month is an episode: my answers become memory and the next month is replayed with it; the outcome is my review effort and silent errors (`evals/eval_learning.py`). The same idea on the Receipts page: a store or product name I correct is remembered and applied to the next receipts (`cloud/receipts.py`). The app learns by memory, never by retraining the model | Queue 14% → 2–3%; the curve exposed a bug (one PayPal answer became a rule for every PayPal merchant) |
| ★ **A local model for private data** (Personal wiki) | Private mode: Gemma 4 through MLX, no network (`agent/local_categorizer.py`) | 79.7% vs 90.2% cloud, $0, but 83 silent errors vs 32: cloud stays the default |
| **Agents that use tools** | "Ask": Responses API function calling over 5 deterministic tools (`agent/agent.py`) | Right tool 20/20; amounts wrong without tools |
| **Reading documents with AI (images to structured data)** | Receipts page: a photo of a nota fiscal becomes store, date and products under a strict schema; code checks that the products add up to the total and scrubs CPF and card numbers (`agent/receipts.py`) | E10: 3/3 receipts exact (17/17 lines), a printed prompt injection ignored, no personal identifier kept |
| **The model writes a specification, the code executes it** | "My charts" on Home: the model fills a strict chart schema; code checks each field against the person's own categories and accounts, computes and draws (`agent/charts.py`) | E8: 12/12 requests (English and Portuguese, 2 refusals); an injected request can't show income as spending |
| **Guardrails and prompt injection** | Transaction text treated as untrusted data; injected memos in the test set; refusals; the people-and-airlines guardrail | Injected memos sent to review 3/3; agent resisted 4/4; declined 8/8 |
| **Calibration and error analysis** | Is "high confidence" really right more often? What would each cut cost in questions and silent errors? Every silent error inspected and sorted by cause (`evals/eval_calibration.py`) | High 94–95%, medium 68–78%: the cut stays. Of 36 silent errors, 24 are my conventions from 3 merchants, 8 caught by the guardrail |
| **Human in the loop** | Review queue, rule preview before saving, "approve all similar", the merchant check, undo everywhere | My real review: 76 answers cleared 225 transactions |
| **Prompting with user context** | Rules of thumb per person, added to the categorizer's instructions; AI proposes new rules from my overrides | What I *said* lowered agreement (71% → 67%); rules learned from what I *did* raised it (87%) |
| ★ **Full-stack app with auth and per-user isolation** (Networking tracker) | Supabase Auth, Postgres Row Level Security, Vercel; the API queries as the user, with no service key (`cloud/`, `api/`) | RLS proof; sign-up and login worked on the first real try |
| **RAG: retrieval with embeddings** (Personal wiki) | Stores the app has never seen: my most similar past answers are retrieved (embeddings, cosine similarity) and shown to the categorizer as examples of my conventions (`agent/retrieval.py`). Memory covers the same store; retrieval covers *similar* ones | E11 on my own statements, 106 transactions from new stores, 4 runs each: accuracy 43% → 53%, questions 70 → 63, silent errors unchanged |

**Design decision: no fine-tuning.** I considered training a model on my answers and decided against it: each
person has a few hundred transactions and their own conventions, and conventions change. Memory rules, rules of
thumb and retrieval fix the errors that matter at once, per person, for a fraction of a cent, and can be undone.

## Two ways to use it, and which one matters

| | **My data** (the product) | **Synthetic demo** (support) |
|---|---|---|
| Who | anyone with their own bank statements | anyone who wants to see the app without sharing anything (my sponsor, visitors) |
| What for | categorize my real money, learn from my answers, show where it goes and whether a plan fits | showing the app, and **evaluation**: accuracy and learning curves are measured on synthetic data with my blind labels, because a fixed test set can be rerun and compared |
| Does it learn? | yes, from my answers, for me only | each person's demo practice is theirs and changes nothing else |

**Nothing flows between people.** My decisions, memory rules and rules of thumb are mine (Row Level Security);
what I did on the demo does not touch my real data, and my categories do not change anyone else's. What *is*
shared is the app itself: the same model and instructions, and every improvement that came from testing on my own
data (the guardrail for payments between people and airlines, learning from every answer, the merchant check,
rules of thumb whose defaults came from my conventions; each person can change theirs).

## Online version

**https://finance-agent-luiza.vercel.app**
- **Anyone:** explore the synthetic persona, read-only.
- **With an account:** your approvals and rules on the demo are saved, and under **My data → My statements** you can
  upload your own accounts from **any US bank**: an **OFX/QFX** export (the "Quicken" download; it carries the account
  type and balance), a **CSV** export (you name the account and pick its type), or a Bank of America **PDF**
  statement (must reconcile to the cent). Files are read in memory and not stored; the transactions are private to
  you (RLS); each import can be deleted on its own, and "Delete my data" removes everything.
- **Brazilian banks too:** OFX from Itaú, Bradesco, Banco do Brasil, Santander, Inter or C6, and CSV from Nubank
  (account and card) or others (decimal commas, day-first dates, Portuguese headers). The first account sets the
  currency the person sees (dollars or reais); an account in the other currency is converted at the Banco Central's
  official PTAX rate of each transaction's date, and the original amount and rate are kept and shown.
- **[My real-data story](https://finance-agent-luiza.vercel.app/story):** what the agent found on my own six months
  of statements, with redacted screenshots.

Upload limits: 20 files per user per day; AI categorization only when `OPENAI_API_KEY` is set in Vercel, and the
whole app stops calling the model for the day at `DAILY_APP_CAP_USD` (default $1). Without a key, keyword rules make a
first guess and every row goes to review.

| Part | File |
|---|---|
| Tables, constraints and RLS policies (forced; one per operation; signed-out users revoked) | `cloud/schema.sql` |
| Uploaded statements and transactions, usage limits, whole-app spend function | `cloud/schema_v2.sql` |
| Upload: parse in memory, reconcile, categorize, save as the user | `cloud/upload.py` |
| Readers for OFX/QFX and CSV exports from any bank (columns by header name, sign conventions, day-first dates) | `agent/importers.py`, `tests/test_importers.py` |
| US dollar / Brazilian real conversion at the PTAX rate of each day (weekends use the last business day; no rate, no import) | `agent/fx.py`, `tests/test_upload_multibank.py` |
| Proof in the real database: two throwaway users in a rolled-back transaction | `cloud/rls_proof.sql` |
| Per-user storage, queried with the user's own token (no service key) | `cloud/store.py` |
| Vercel function: the same JSON API as the local app (`review.app.handle`) | `api/index.py` |
| Tests: state is kept per user; a forged session is rejected; uploads refuse what they should | `tests/test_cloud.py`, `tests/test_upload.py` |

The Ask tab online replays the 30 recorded evaluation questions. Live questions run only if an
`OPENAI_API_KEY` is set in Vercel, capped at 10 per user per day (logged in `ask_log`).

### First real use online

Sign-up and login worked on the first try; the first real uploads exposed three problems (an API key pasted with a
hidden newline, screens before a full month of data, the agent not being allowed to upload files for me), each fixed
and tested. Comparing the AI with no memory against my own answers then led to the guardrail and to learning from
every answer. The full account, with production evidence (counts only), is in
[RESULTS.md](docs/RESULTS.md#first-real-use-online-the-full-account-2026-11-07).

## Screens (synthetic demo persona; nothing real)

| **Home:** averages, next actions, savings goal | Spending by category and month |
|---|---|
| ![Overview](docs/img/overview.jpg) | ![Spending](docs/img/spending.jpg) |
| **Does it fit?** Cash projection against my minimums | **Ask:** the agent picks a tool; every number is checked |
| ![Does it fit](docs/img/does_it_fit.jpg) | ![Ask](docs/img/ask.jpg) |

**To review:** one queue. The AI's unsure answers come first (a payment between people waits for me even when the
AI is confident); each answer becomes memory for similar transactions:

![Review](docs/img/review.jpg)

## How it is built

| Part | File | Idea from MBA 290T |
|---|---|---|
| Categorizer: OpenAI `gpt-6-luna` with strict JSON schema and confidence; batches; retries; cost ledger | `agent/llm_categorizer.py` | Spotify pipeline: LLM classifier + ledger |
| Rules baseline | `agent/rules.py` | Compare against a baseline |
| Held-out test world (unseen merchants, injected memos) | `scripts/world_test.py` | Custom LLM: fixed test set, never tuned on |
| Merchant memory: every review answer becomes a rule for similar transactions (suggest-only when context-dependent; hardens after two confirmations); "approve all similar"; newest wins | `agent/memory.py`, `review/app.py` | Human in the loop; learning from experience |
| Guardrail: no auto-filing of payments between people or airline charges without memory | `agent/guardrails.py` | Guardrails, from real-data errors |
| "Check the AI's work, once": confident answers grouped by merchant, approved or fixed in blocks (from E2 with my labels) | `review/app.py` (`audit_groups`), `review/review.html` | Human in the loop; evaluation-driven design |
| Rules of thumb: each user's conventions (7 questions + own rules + AI-proposed rules whose evidence the code checks), followed by the categorizer | `config/rubric.json`, `agent/rubric.py` | Prompting with user context; verifier |
| Deterministic money tools: spending by month, travel, does it fit, savings goal | `agent/tools.py` | Tools do the math |
| AI summary and number verifier | `agent/explain.py` | Verifier / guardrails |
| Tool-calling agent (Responses API function calling, 5 tools) | `agent/agent.py` | Agents that use tools |
| Local private mode (Gemma 4 via MLX, offline) | `agent/local_categorizer.py` | Personal wiki: local model |
| Review screen and dashboard (local web app) | `review/app.py`, `review/review.html` | Full-stack app |
| BofA PDF statement importer; every statement must reconcile to the cent | `agent/import_bofa.py` | Reliability |

## Run it

```bash
/opt/homebrew/bin/python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                        # add OPENAI_API_KEY
.venv/bin/python -m review.app --demo       # synthetic demo at http://127.0.0.1:8766
```

The app has five tabs, plus **How it works** (shown first on a first visit). The flow is: upload a statement, answer the rules of thumb, clear **To review**, read **Home**.
- **Home:** this month in detail (where it went against my averages, pace through the month against a typical
  month, top merchants, biggest purchases; any month can be picked), spending by category and month (travel counted
  when paid or when taken), **my charts** (ask for a chart in your own words; the AI picks what to show, the code
  checks it and computes the numbers), next actions, savings goal, and an AI summary whose numbers are all checked.
- **To review:** one queue with one count, in order: what the AI is unsure about; a one-time check of what it
  filed on its own, grouped by merchant; and (online, own data) earlier answers my rules of thumb disagree with.
  Every answer teaches the app.
- **Ask:** the tool-using agent.
- **Does it fit?:** the trip and purchase check against my minimums.
- **My data:** all transactions (filter by source: AI, memory, me), memory rules, and online, my statements, rules
  of thumb and plan.

With my real data, the same app runs without `--demo` on `data/private/`:
1. `python -m agent.import_bofa`
2. `python -m agent.llm_categorizer --data data/private/bofa --runs-dir data/private/runs --run-id llm-v1-bofa`
3. `python -m review.app`

## Tests and evaluations

```bash
.venv/bin/python -m unittest discover tests          # unit tests, answers worked out by hand
.venv/bin/python -m evals.eval_categorizer --data data/synthetic_test runs/rules-test/predictions.csv runs/llm-v1-test/predictions.csv   # E1
.venv/bin/python -m evals.eval_learning              # E2 learning curve (no API calls)
.venv/bin/python -m evals.eval_agent                 # E3/E4/E5 agent: 30 cases (~$0.01)
.venv/bin/python -m evals.eval_calibration           # E9 confidence calibration + error analysis (no API calls)
.venv/bin/python -m evals.eval_retrieval --real --runs=4   # E11 RAG on my own statements (private; ~$0.01)
.venv/bin/python -m evals.eval_receipts              # E10 receipts: 3 made-up photos (~$0.001)
.venv/bin/python -m evals.eval_charts                # E8 "ask for my own chart": 12 requests (~$0.002)
HF_HUB_OFFLINE=1 ~/local-gemma/.venv/bin/python -m agent.local_categorizer --data data/synthetic_test --run-id local-gemma-e4b-test   # E6
```

Results and what each one taught me are in [docs/RESULTS.md](docs/RESULTS.md).

## Synthetic data

- `scripts/generate_synthetic.py` (dev world, seed 42) and `--world test` (held-out world, seed
  2026) write transactions, hidden ground truth and accounts. They cover 2 personas, 6 months and
  9 accounts.
- Each transaction is tagged clean, messy, ambiguous, opaque, P2P with or without a memo, or
  adversarial (prompt-injection memos).
- `scripts/make_demo.py` builds `data/demo`, the demo the app serves: persona A with statements,
  balances and a plan.

## Golden labels (blind)

```bash
.venv/bin/python -m review.golden_review     # http://127.0.0.1:8765: label the 76 test descriptors blind
.venv/bin/python -m evals.build_golden       # per-transaction golden labels + where I disagree with the generator
.venv/bin/python -m evals.eval_categorizer --data data/synthetic_test --golden data/golden/golden_test.csv runs/rules-test/predictions.csv runs/llm-v1-test/predictions.csv
.venv/bin/python -m evals.eval_learning      # E2 uses my golden labels automatically once they exist
```

## Adding a new month of my statements

```bash
# put the new PDFs in data/private/inbox, then:
.venv/bin/python -m agent.monthly            # import (stable IDs), categorize only new rows, snapshot before review
.venv/bin/python -m review.app               # review the new month
.venv/bin/python -m agent.monthly --score data/private/runs/heldout/<date>.csv   # held-out accuracy on my own data
```
