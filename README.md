# Finance Agent

A personal-finance AI agent, built for my Applied Agentic AI Independent Study at Haas (MBA 290T
foundations). It comes from my own user research: young professionals give up on finance apps
because they take too much manual work and don't help them decide anything.

**What it does:**
- Categorizes transactions across accounts, and asks me only when it is unsure.
- Turns each of my answers into memory for next month.
- Shows where the money goes, month to month.
- Answers "does this trip fit?" with my balances before and after.
- Tracks my savings minimums.
- Answers questions with a tool-using agent whose every number is checked against the code's
  calculations.

**The rule behind the design:** the AI explains, the code calculates.
- The model chooses categories and tools, and writes the words.
- Every amount comes from deterministic, unit-tested code.
- A verifier rejects any number in an answer that the tools did not produce.
- Guidance, not advice: no investment picks, no moving money.

I use it on **my own Bank of America data**. That data stays on my computer (`data/private/`,
gitignored). Everything in this repository is synthetic.

- [Research](docs/RESEARCH.md) · [Plan and evaluation](docs/PLAN.md) · [Results](docs/RESULTS.md) · [Security](docs/SECURITY.md) · [User tests](docs/USER_TESTS.md) · [Sources](docs/SOURCES.md) · [Hours log](docs/HOURS_LOG.md)

## One idea from each MBA 290T assignment

Each assignment from *From Zero to AI Agents* gave this project one idea.

| Assignment | What I learned there | How it shows up here | Evidence |
|---|---|---|---|
| **Custom LLM** (nanoGPT, fixed 48-question test) | Score the model on a fixed test, before and after every change, and never edit the test. | A held-out **test world** of unseen merchants, frozen and never tuned on. Every version of the categorizer, verifier and local model is scored on it. | E1 against my blind labels: LLM 90.2% vs rules 27.2% (92.2% / 29.0% against the generator's). Rules had scored 97% on the dev world, which is why the frozen test matters. |
| **Ms. Pac-Man** (DQN) | An agent learns from experience. Measure that learning over episodes with fixed seeds, and judge the outcome, not a proxy. | The **learning curve**: each month is an episode. My answers become merchant memory, and the next month is replayed with that memory. The outcome is how much I must review and how many errors slip through silently, not the model's accuracy alone. | E2 (my labels): review queue **14.2% → 2.4%** by month 3; silent errors 5.2% → ~1% when I also audit the AI's confident answers once. The curve also exposed a bug: one answer about `PAYPAL *X` became a rule for every PayPal merchant. |
| **Personal wiki** (local Gemma, offline) | A small local model keeps private data on the laptop. | A **private mode** that categorizes with Gemma 4 through MLX, with no network calls. | E6 against my labels: 79.7% vs 90.2% for the cloud model, at $0, but 83 silent errors vs 32. The cloud model stays the default. |
| **Spotify insight pipeline** (LLM classifier at scale) | Use an LLM classifier with a strict schema, keep golden labels apart from tuning, add a verifier, and record the cost of every call. | The **categorizer** (strict JSON, confidence, batches, retries), the **review queue**, my **blind golden labels**, a second-opinion verifier, and a cost ledger. | E7: under $0.01 per user per month. The verifier was a negative result (silent errors 2 → 28 on test), so it stays off. Golden labels: done (90.6% agreement with the generator; the rest are my conventions). |
| **Networking tracker** (full stack, Postgres RLS, Vercel) | A real app keeps each user's data separate, and the database enforces it. | The **online version** at https://finance-agent-luiza.vercel.app: sign-in (Supabase Auth), and each user's approvals, rules, action choices and questions in Postgres tables with Row Level Security. The API holds no service key; it queries as the user, with the user's own token. Everyone starts from the same synthetic persona; no real data is online. | `cloud/rls_proof.sql`, run in the real database: user B saw 0 of A's rows, changed 0, and was blocked from writing a row as A; signed-out access denied. |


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

Upload limits: 20 statements per user per day; AI categorization only when `OPENAI_API_KEY` is set in Vercel, and the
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

### First real use online (2026-11-07)

**Sign-up and login worked on the first try** — the part of this project that comes from the networking tracker
assignment. I created an account with my email and a password (Supabase Auth), stayed signed in across page
loads, and switched between "Demo persona" and "My statements" in the header. Everything I uploaded is stored under
my user id and protected by Row Level Security. Evidence from the production database (counts only):

| Check | Result |
|---|---|
| Accounts created / signed in | 1 / 1 active session |
| Statements and transactions saved, all under that one user | 1 statement, 17 transactions |
| Upload logged for the per-user daily limit | 1 |
| Model cost of the upload | $0.0004 |
| Same data requested without signing in | refused ("Sign in to upload your statements", HTTP 401) |
| A forged token | refused ("Your session has expired", HTTP 401) |
| Another user reading or changing these rows | 0 rows visible, 0 changed (`cloud/rls_proof.sql`, results in `docs/RESULTS.md`) |

Then I uploaded one of my own statements. Three things went wrong, and each is now fixed and tested:

| What happened | Cause | Fix |
|---|---|---|
| Upload failed with "connection error" | The API key pasted into Vercel ended with an invisible newline, which the HTTP client rejects | The key is cleaned before use; and if the AI fails for any reason, the upload still succeeds with keyword rules and every row goes to review |
| My Chrome extension was not allowed to upload a file for me | Claude Code's safety rules block sending local files to a website | I upload my own statements; the agent never does |
| Spending, goal and next actions crashed after the first upload | One statement (Sep 29 – Oct 28) covers no complete month, so there are no averages yet | Screens show "no full month yet"; regression test `test_every_screen_works_before_a_full_month` |

After the fixes: the savings statement was read (17 transactions, reconciled), the AI filed 9 on its own and sent 8 to review.

Then I uploaded eight more (Aug–Oct, all three accounts: 225 transactions, $0.0065 of model calls) and compared the
online AI, which has **no memory**, with my own answers from the local app. The AI alone agreed with me on 57% of
the transactions I had to decide, and was confidently wrong on 16, all about context it can't see (was this flight
for me or for a friend who paid me back?). With my memory rules, the review queue for the same three months is 7
transactions instead of 86. Details: [Real-data accuracy](docs/RESULTS.md).

That led to two changes: a **guardrail** (no auto-filing of payments between people or airline charges without memory)
and **learning from every answer**, with "approve all similar". Replaying the same three months: 68 clicks and
**0 silent errors**, against 86 clicks and 16 silent errors before.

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

The app has five tabs. The flow is: upload a statement, clear **To review**, read **Home**.
- **Home:** this month in detail (where it went against my averages, pace through the month against a typical
  month, top merchants, biggest purchases; any month can be picked), spending by category and month (travel counted
  when paid or when taken), next actions, savings goal, and an AI summary whose numbers are all checked.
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
