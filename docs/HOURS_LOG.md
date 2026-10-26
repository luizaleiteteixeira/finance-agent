# Hours log (target: 45 hours)

Count only time spent on this independent study. Fill in hours yourself; Claude can draft the
activity lines from the work done in a session, but the hours must be your real time.

| Date | Hours | Phase | Activities and decisions |
|---|---|---|---|
| 2026-10-26 | _ | Selection & problem definition | Reviewed my MBA 290T projects (networking tracker, personal wiki, custom LLM, Ms. Pac-Man DQN, Spotify pipeline) for reusable ideas. Chose a new project: an AI finance agent with a human review queue for categories. Decided on synthetic data only (no real bank data) and investment advice out of scope. Created the repository, scope, plan, and synthetic data generator (2 personas, 3 adversarial memos). |
| 2026-10-26 | _ | Implementation / testing | (Built with Claude Code.) Organized the plan by deliverables instead of weeks. Built the rules baseline and the GPT-6 Luna categorizer with a review queue driven by confidence. Built the E1 evaluation. Found that the dev-world score was inflated (rules 97%), so I added a held-out test world of unseen merchants: rules fell to 27%, the LLM held 91% with 98.8% precision on auto-filed rows and 61/69 errors caught by review. Fixed a JSON-parsing failure. Cost so far $0.035. |
| 2026-10-26 | _ | Research & design | (With Claude Code.) Brought in my customer research and product brief. Wrote an anonymized summary (RESEARCH.md) and realigned scope and plan to the brief: savings target, ranked actions, scenarios, weekly digest, freshness warnings; card optimizer, budgets and cross-border out. Switched personas to the target user and reran E1 (LLM 92% vs. rules 29% on unseen merchants). Found and fixed a parse-failure fallback. |

## Totals by phase

| Phase | Planned | Logged |
|---|---|---|
| Project selection and problem definition | 4 | |
| Focused research and project design | 6 | |
| Implementation | 20 | |
| Testing, evaluation, and iteration | 10 | |
| Documentation, log, and submission | 5 | |
| **Total** | **45** | |
