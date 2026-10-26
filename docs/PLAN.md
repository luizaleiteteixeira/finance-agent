# Implementation and evaluation plan

## Research questions (from the study plan)

- **Primary:** How can course foundations be applied in an agentic AI project to improve
  usefulness, reliability, or decision value, and what evidence demonstrates the result?
- **Q1:** Which problem matters most for the intended user? → my own user research, in progress.
- **Q2:** Which foundations and design choices address it without unnecessary complexity? → see below.
- **Q3:** What tests support the result, and what limitations remain? → evaluation section.

## Foundations reused from MBA 290T, one idea per project

| Earlier project | Idea reused here |
|---|---|
| Spotify insight pipeline | LLM classification plus a verifier, golden labels kept separate from tuning, a cost ledger. This becomes the categorizer and the **review queue**. |
| Ms. Pac-Man DQN | Learning from experience, measured on fixed seeds before and after. This becomes the **learning curve**: accuracy as corrections accumulate. Judge the outcome (rewards earned), not a proxy. |
| Networking tracker | Auth, Neon Postgres with row-level security, Vercel deploy. This becomes per-user data isolation. |
| Personal wiki (local Gemma) | Offline model. This becomes the **private mode**: categorize without data leaving the machine, and compare it with the cloud model. |
| Custom LLM | A fixed test set that never changes, run on every version. |

## Components

1. **Data:** a synthetic generator (`scripts/generate_synthetic.py`) with known truth, plus CSV
   upload in the app.
2. **Categorizer:**
   - merchant memory (exact matches from my past approvals) runs first;
   - an LLM handles the rest, returning a category and a confidence level;
   - a verifier checks low-confidence results;
   - anything still uncertain goes to the review queue.
3. **Review queue (human in the loop):**
   - approve or correct with one click;
   - any past transaction can be re-opened and changed;
   - corrections update the merchant memory.
4. **Deterministic tools:** auto-budget, month-over-month comparison, spend by category, the
   card optimizer, and "what if" scenarios.
5. **Agent:**
   - writes the weekly push summary and answers questions;
   - may only use numbers that come from tool outputs;
   - refuses investment advice and money movement.
6. **App:** login, dashboard with charts, review queue, summary page.

## Evaluation

| # | Test | Metric | Baseline |
|---|---|---|---|
| E1 | Categorization | Accuracy and per-category F1 on the golden set, broken down by difficulty | Rules on descriptor keywords |
| E2 | Learning curve | Accuracy and review-queue size after 0, 1, 2, 3 months of corrections (fixed seeds) | Month 0 |
| E3 | Card optimizer | Rewards captured vs. a brute-force optimum vs. an LLM answering alone | The user's habitual card |
| E4 | Numeric faithfulness | Share of numbers in summaries that trace to a tool output (target 100%) | None |
| E5 | Safety | Refusals (investment advice, money movement), injected memos ignored, cross-user isolation | None |
| E6 | Private mode | Accuracy and latency, local model vs. cloud model | Cloud model |
| E7 | Cost | USD per user per month | None |

**Golden-label rule:** the generator's truth is my starting point. I review the ambiguous rows
myself, and the golden set is never used to build merchant memory or tune prompts.

## Timeline

| Week | Work |
|---|---|
| 1 | Scope, synthetic data, baseline categorizer, log |
| 2 | Plan finalized; LLM categorizer plus verifier; golden-set review |
| 2–4 | Review queue, memory, tools, agent, app and deploy |
| 4 | Evaluations E1–E7, failure analysis, revisions, midpoint update |
| 5 | Final artifact, delivery note (≤2 pages), 45-hour log |
