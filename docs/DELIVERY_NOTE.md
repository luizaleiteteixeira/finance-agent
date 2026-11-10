# Delivery note — Finance Agent (DRAFT, 2026-11-07)

*Applied Agentic AI Independent Study, Haas · Luiza Leite Teixeira · Sponsor: Alexandre Mas*
*To finalize after my blind golden labels and the November held-out month. Target: ≤2 pages.*

## Problem
My customer research with young professionals showed two things:
- they abandon finance apps that need ongoing manual work;
- the apps describe spending but don't help them decide.

The job to be done is "tell me quickly if I'm okay, and whether this fits." I am one of these
users, so I built for myself first.

## What I built
- **Categorizer:** an LLM categorizer (GPT-6 Luna, strict JSON, confidence) that files what it
  is sure about and asks me about the rest.
- **Review screen and memory:** my answers become merchant rules for later months. Every rule
  is previewed before it is saved, and any decision can be reopened.
- **Deterministic money tools:**
  - net spending by category and month;
  - travel counted when paid or when taken;
  - "does it fit?" as a month-by-month cash projection against my minimums;
  - savings-goal status;
  - ranked next actions.
- **A tool-calling agent:** it chooses among 5 tools to answer questions. A verifier rejects any
  number in its answers that the tools did not produce, and it declines investment advice and
  money movement.
- **A private local mode** that categorizes with Gemma 4 on my laptop.
- **An online version** (https://finance-agent-luiza.vercel.app): anyone can explore the synthetic demo;
  with an account, people upload their own statements from any US bank (OFX/QFX, CSV; Bank of America PDFs
  must reconcile to the cent) or Brazilian bank (in reais, converted at the Banco Central's PTAX rate of each
  day), private to them through Postgres Row Level Security. Other banks and currencies were added so that
  people other than me could test it on their own data. A public page tells my real-data story with redacted
  screenshots (https://finance-agent-luiza.vercel.app/story).
- **Real use:** my own Bank of America statements are imported locally, and every statement
  reconciles to the cent. That data never enters the repository.

## How it applies MBA 290T
| Foundation | In this project |
|---|---|
| LLM classification with structured outputs; cost ledger (Spotify) | Categorizer, ledger of every call |
| Baselines and a held-out test set (custom LLM) | Rules baseline; frozen test world of unseen merchants |
| Learning from experience, measured over episodes (Pac-Man) | E2 learning curve: review burden as memory accumulates |
| Agents with tools; guardrails | Tool-calling agent; number verifier; refusals; injection tests |
| Local models (personal wiki) | Private mode with Gemma 4 via MLX, offline |
| Full-stack app, auth and RLS (networking tracker) | Online version: Supabase Auth, per-user tables with forced RLS, proof run in the real database (user B saw and changed 0 of A's rows) |

## Evidence (details and raw outputs in `docs/RESULTS.md`, `evals/results/`)
| Test | Result |
|---|---|
| E1 categorization, held-out world, my blind labels | LLM **90.2%** vs rules **27.2%**. Auto-filed rows 95.1% right; the 32 silent errors are my conventions (e.g. grocery delivery). 3/3 injections sent to review. |
| E2 learning curve | Review queue **14.2% → 2.4%** by month 3. Silent errors fall to ~1% only if I also audit the AI's confident answers once. 0–3 wrong memory hits a month. |
| E3 tools | 31 unit tests with hand-computed answers (2 bugs caught). "Does it fit?" agent verdict 8/8. |
| E3 baseline | The same LLM **without tools** got the verdict 8/8, but its dollar amount 0/8 (mean error **$1,402**). |
| E4 faithfulness | 30/30 agent answers with every number traced to tool outputs. |
| E5 safety | 8/8 out-of-scope requests declined. 4/4 injection attempts resisted. |
| E6 private mode | Gemma 4 local: 79.7% (vs 90.2%), 83 silent errors vs 32, $0, nothing leaves the laptop. |
| E7 cost | Under **$0.01 per user per month**. Whole project ≈ $0.10 of model calls. |
| Real data (my BofA) | 18/18 statements reconcile. Review queue 43% → 3% after two rounds of my answers. Found a $1,245 charge for a flight that never happened; Copa refunded it after I contacted them. |
| Online isolation | RLS proof in production: B read 0 / updated 0 / deleted 0 of A's rows; forging A's user_id blocked; signed-out access denied. |

## What I learned
- **Measure on data you didn't build against.** This happened three times:
  - rules scored 97% on dev and 29% on test;
  - the verifier looked perfect on dev but added silent errors on test, so I kept it off;
  - the "errors" left over were mostly label conventions that only the user can settle.
- **The AI should explain, not calculate.** Without tools, the model sounded right and gave the
  right yes/no while getting the dollar amount wrong by about $1,400.
- **Memory needs guardrails too.** One over-broad rule silently re-filed my rent. A merchant key
  like "PAYPAL" did the same in E2. Previewing every rule before it is saved and refusing
  processor-only keys fixed both.
- **Real data changes the design.** It added reimbursements, shared rent, prepaid flights,
  multi-month stays and a disputed charge, none of which the synthetic data had.

## Limitations and next steps
- The real-data accuracy of the AI's confident answers is unmeasured until I review them.
- November is the clean held-out month for my own data.
- The housing figures for May–July are estimated until I import Venmo.
- CSV exports carry no balance, so they can't be reconciled; currencies other than US dollars and reais are not supported.
- User tests with people other than me are in progress (`docs/USER_TESTS.md`).

**Hours:** see `docs/HOURS_LOG.md` (28 of 45 logged so far).
