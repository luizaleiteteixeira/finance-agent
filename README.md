# Finance Agent (working name)

An AI agent for personal finance, built for my Applied Agentic AI Independent Study at Haas.
It categorizes transactions and sends the uncertain ones to a review queue. Every approval or
correction teaches it for next month. It also builds the budget and charts automatically,
recommends which card to use, and writes a short weekly summary of what to do next.

**Status:** D1 and D2 done (scope, data, categorizer v1). Next is D3: golden-label review, the
review queue, and merchant memory. See [Results](docs/RESULTS.md).

- [Scope](docs/SCOPE.md) · [Plan and evaluation](docs/PLAN.md) · [Results](docs/RESULTS.md) · [Sources](docs/SOURCES.md) · [Hours log](docs/HOURS_LOG.md)

## Synthetic data

```bash
python3 scripts/generate_synthetic.py
```

The script writes `data/synthetic/transactions.csv` (what the app sees), `ground_truth.csv`
(hidden answers for evaluation), and `accounts.csv`. The default world has 746 transactions
across 2 personas and 8 accounts, in USD and BRL. Each row has a difficulty tag: clean, messy,
ambiguous, P2P with or without a memo, or adversarial.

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
