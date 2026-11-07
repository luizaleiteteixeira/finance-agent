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

- [Research](docs/RESEARCH.md) · [Plan and evaluation](docs/PLAN.md) · [Results](docs/RESULTS.md) · [Sources](docs/SOURCES.md) · [Hours log](docs/HOURS_LOG.md)

## Screens (synthetic demo persona; nothing real)

| Overview: next actions, savings goal, AI summary with verified numbers | Spending by category and month |
|---|---|
| ![Overview](docs/img/overview.jpg) | ![Spending](docs/img/spending.jpg) |
| **Does it fit?** Cash projection against my minimums | **Ask:** the agent picks a tool; every number is checked |
| ![Does it fit](docs/img/does_it_fit.jpg) | ![Ask](docs/img/ask.jpg) |

Review queue: approve with ✓ or correct, and optionally remember the correction for similar
transactions after previewing every change:

![Review](docs/img/review.jpg)

## How it is built

| Part | File | Idea from MBA 290T |
|---|---|---|
| Categorizer: OpenAI `gpt-6-luna` with strict JSON schema and confidence; batches; retries; cost ledger | `agent/llm_categorizer.py` | Spotify pipeline: LLM classifier + ledger |
| Rules baseline | `agent/rules.py` | Compare against a baseline |
| Held-out test world (unseen merchants, injected memos) | `scripts/world_test.py` | Custom LLM: fixed test set, never tuned on |
| Merchant memory: my answers become rules; newest wins; previewed before saving | `agent/memory.py`, `review/app.py` | Human in the loop |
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

The app has these tabs:
- **Ask:** the agent.
- **Needs review:** approve or correct; a correction can become a rule for similar transactions.
- **AI filed / From my memory / Decided by me / All:** go back and change anything.
- **Spending:** charts by category and month; travel counted when paid or when taken; goal
  status; AI summary.
- **Does it fit?:** the trip and purchase check.
- **Memory rules:** every rule, deletable.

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
