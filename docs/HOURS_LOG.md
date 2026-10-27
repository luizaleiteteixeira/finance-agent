# Hours log (target: 45 hours)

Count only time spent on this independent study. Fill in hours yourself; Claude can draft the
activity lines from the work done in a session, but the hours must be your real time.

| Date | Hours | Phase | Activities and decisions |
|---|---|---|---|
| 2026-10-26 | 0.5 | Selection & problem definition | Wrote the introduction and chose the topic. Reviewed my MBA 290T projects (networking tracker, personal wiki, custom LLM, Ms. Pac-Man DQN, Spotify pipeline) for reusable ideas and talked with other people about which project made the most sense. Chose a new project: an AI finance co-pilot with a human review queue for categories. Decided on synthetic data only (no real bank data) and investment advice out of scope. |
| 2026-10-26 | 1.5 | Research & design | Thought through and wrote the implementation plan and project description: deliverables D1–D8, evaluations E1–E7, and the idea each earlier project contributes. Organized the plan by deliverables instead of weeks. |
| 2026-10-26 | _ | Implementation / testing | (Built with Claude Code.) Created the repository and synthetic data generator (2 personas, 3 adversarial memos). Built the rules baseline and the GPT-6 Luna categorizer with a review queue driven by confidence. Built the E1 evaluation. Found that the dev-world score was inflated (rules 97%), so I added a held-out test world of unseen merchants: rules fell to 27%, the LLM held 91% with 98.8% precision on auto-filed rows and 61/69 errors caught by review. Fixed a JSON-parsing failure. Cost so far $0.035. |
| 2026-10-26 | _ | Research & design | (With Claude Code.) Brought in my customer research and product brief. Wrote an anonymized summary (RESEARCH.md) and realigned scope and plan to the brief: savings target, ranked actions, scenarios, weekly digest, freshness warnings; card optimizer, budgets and cross-border out. Switched personas to the target user and reran E1 (LLM 92% vs. rules 29% on unseen merchants). Found and fixed a parse-failure fallback. |

## Totals by phase

| Phase | Planned | Logged |
|---|---|---|
| Project selection and problem definition | 4 | 0.5 |
| Focused research and project design | 6 | 1.5 |
| Implementation | 20 | |
| Testing, evaluation, and iteration | 10 | |
| Documentation, log, and submission | 5 | |
| **Total** | **45** | **2.0** |
