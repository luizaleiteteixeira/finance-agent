# Finance Agent (working name)

An AI agent for personal finance, built for my Applied Agentic AI Independent Study at Haas.
Its core job comes from my user research: "tell me in 30 seconds if I'm okay, and what to change."
It categorizes transactions and asks me only when it is unsure; each answer teaches it for next
month. It tracks one savings target, ranks the next one to three actions, answers "can I afford
this?" scenarios, and sends a 30-second weekly digest.

**Status:** D1 and D2 done (scope, data, categorizer v1). Next is D3: golden-label review, the
review queue, and merchant memory. See [Results](docs/RESULTS.md).

- [Research](docs/RESEARCH.md) · [Scope](docs/SCOPE.md) · [Plan and evaluation](docs/PLAN.md) · [Results](docs/RESULTS.md) · [Sources](docs/SOURCES.md) · [Hours log](docs/HOURS_LOG.md)

## Synthetic data

```bash
python3 scripts/generate_synthetic.py
```

The script writes `data/synthetic/transactions.csv` (what the app sees), `ground_truth.csv`
(hidden answers for evaluation), and `accounts.csv`. The default world has 748 transactions
across 2 personas (the brief's target user: employed, 3–7 years post-grad) and 9 accounts. Each
row has a difficulty tag: clean, messy, ambiguous, P2P with or without a memo, or adversarial.

A second, held-out world uses merchants the rules and prompts were never written against:

```bash
python3 scripts/generate_synthetic.py --world test
```

## Categorizer and evaluation (E1)

```bash
/opt/homebrew/bin/python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # add OPENAI_API_KEY
.venv/bin/python -m agent.rules --data data/synthetic_test --run-id rules-test
.venv/bin/python -m agent.llm_categorizer --data data/synthetic_test --run-id llm-v1-test
.venv/bin/python -m evals.eval_categorizer --data data/synthetic_test runs/rules-test/predictions.csv runs/llm-v1-test/predictions.csv
```

## Golden-label review (D3)

```bash
.venv/bin/python -m review.golden_review     # open http://127.0.0.1:8765 and label each descriptor
.venv/bin/python -m evals.build_golden       # per-transaction golden labels + agreement report
```

The page shows each of the 76 unique descriptors in the test world, blind: neither the
generator's answer nor the model's is visible. Every click is saved right away, and any label can
be changed later.
