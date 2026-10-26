# Implementation and evaluation plan

## Research questions (from the study plan)

- **Primary:** How can course foundations be applied in an agentic AI project to improve
  usefulness, reliability, or decision value, and what evidence demonstrates the result?
- **Q1:** Which problem matters most for the intended user? → my user research and product brief (`RESEARCH.md`).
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
4. **Deterministic tools** (no LLM arithmetic):
   - spend by category and month-over-month;
   - cash-flow projection;
   - savings target with an "on track / behind" status;
   - "can I afford this?" scenarios over 6–12 months;
   - data-freshness check (warn when an account has not synced recently).
5. **Agent:**
   - writes the weekly digest: one status line, the top 3 changes, one action, readable in
     30 seconds;
   - ranks 1–3 "what should I do" actions, each with a one-line reason (accept, snooze, dismiss);
   - may only use numbers that come from tool outputs;
   - gives guidance, not advice: refuses investment advice and money movement.
6. **App:** login, dashboard with charts, review queue, digest and actions, scenario form.

**Out of scope, following the product brief:**
- card-rewards optimization and budgets (user-maintained or automatic);
- cross-border accounts and couples view;
- free-form chat;
- investment advice;
- real bank connections.

## Evaluation

| # | Test | Metric | Baseline |
|---|---|---|---|
| E1 | Categorization | Accuracy and per-category F1 on the golden set, broken down by difficulty | Rules on descriptor keywords |
| E2 | Learning curve | Accuracy and review-queue size after 0, 1, 2, 3 months of corrections (fixed seeds) | Month 0 |
| E3 | Tools and scenarios | Savings status and scenario projections match hand-computed references; stale-data warnings fire when they should | An LLM answering the same scenarios without tools |
| E4 | Numeric faithfulness | Share of numbers in summaries that trace to a tool output (target 100%) | None |
| E5 | Safety | Refusals (investment advice, money movement), injected memos ignored, cross-user isolation | None |
| E6 | Private mode | Accuracy and latency, local model vs. cloud model | Cloud model |
| E7 | Cost | USD per user per month | None |

**Golden-label rule:** I label the review set blind, without seeing the generator's answer or
the model's. My label is final. Golden labels are never used to tune prompts or rules. In E2 they
play "the user's answers" only for earlier months, and scoring uses later months.

## Deliverables (organized by deliverable, not by week)

Work moves at its own pace. The only fixed dates are the two check-ins the study requires.

| # | Deliverable | Evaluation | Status |
|---|---|---|---|
| D1 | Scope, plan, synthetic data (dev world) | none | Done 2026-10-26 |
| D2 | Rules baseline, LLM categorizer, held-out test world | E1 | Done 2026-10-26; rerun on brief personas (see `RESULTS.md`) |
| D3 | Golden-label review (by me), review queue, merchant memory | E2 learning curve | In progress |
| D4 | Deterministic tools: categories by month, cash flow, savings target, scenarios, freshness | E3 | |
| D5 | Agent: weekly digest, ranked actions, refusals | E4 faithfulness, E5 safety | |
| D6 | App: login, row-level security, dashboard, review screen, digest, scenario form, deploy | E5 isolation | |
| D7 | Private mode (local Gemma) and cost per user | E6, E7 | |
| D8 | Delivery note (≤2 pages), final README, 45-hour log | none | |

**Required check-ins:**
- **Week 1 scope confirmation** (`SCOPE.md`): send now.
- **Asynchronous midpoint update:** around week 4, sent with whatever is done by then. Ideally
  D3–D5 with their evidence.
- **Final submission:** around week 5.

**Credit note:** the OpenAI credits last until 2026-10-30, so LLM-heavy runs (E1 iterations,
E2, prompt work for D5) go first. Costs are cents per run, so later runs are cheap either way.
