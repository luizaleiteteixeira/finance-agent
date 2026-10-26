# Finance Agent (working name)

An AI agent for personal finance, built for my Applied Agentic AI Independent Study at Haas.
It categorizes transactions and sends the uncertain ones to a review queue. Every approval or
correction teaches it for next month. It also builds the budget and charts automatically,
recommends which card to use, and writes a short weekly summary of what to do next.

**Status:** Week 1 (scope and synthetic data).

- [Scope](docs/SCOPE.md) · [Plan and evaluation](docs/PLAN.md) · [Sources](docs/SOURCES.md) · [Hours log](docs/HOURS_LOG.md)

## Synthetic data

```bash
python3 scripts/generate_synthetic.py
```

The script writes `data/synthetic/transactions.csv` (what the app sees), `ground_truth.csv`
(hidden answers for evaluation), and `accounts.csv`. The default world has 746 transactions
across 2 personas and 8 accounts, in USD and BRL. Each row has a difficulty tag: clean, messy,
ambiguous, P2P with or without a memo, or adversarial.
