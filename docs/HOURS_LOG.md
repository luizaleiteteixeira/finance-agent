# Hours log (target: 45 hours)

Count only time spent on this independent study. Fill in hours yourself; Claude can draft the
activity lines from the work done in a session, but the hours must be your real time.

| Date | Hours | Phase | Activities and decisions |
|---|---|---|---|
| 2026-10 (dates to confirm), before 10-26 | 15 | Selection & problem definition | Customer research for this study, started when I learned I would do the independent study: interviews and conversations with young professionals, consolidating the findings into a research synthesis, and writing a product brief describing what I wanted to build. Originals kept private (they name interviewees); anonymized summary in RESEARCH.md. |
| 2026-10-26 to 2026-10-27 | 5 | Research & design | Chose the project and how to apply my MBA 290T projects. Thought through the step-by-step plan, scoped a small core with extensions if time allows, and wrote and revised the project description and implementation plan sent to my sponsor. |
| 2026-10-26 | _ | Implementation / testing | (Built with Claude Code.) Created the repository and synthetic data generator (2 personas, 3 adversarial memos). Built the rules baseline and the GPT-6 Luna categorizer with a review queue driven by confidence. Built the E1 evaluation. Found that the dev-world score was inflated (rules 97%), so I added a held-out test world of unseen merchants: rules fell to 27%, the LLM held 91% with 98.8% precision on auto-filed rows and 61/69 errors caught by review. Fixed a JSON-parsing failure. Cost so far $0.035. |
| 2026-10-26 | _ | Research & design | (With Claude Code.) Brought in my customer research and product brief. Wrote an anonymized summary (RESEARCH.md) and realigned scope and plan to the brief: savings target, ranked actions, scenarios, weekly digest, freshness warnings; card optimizer, budgets and cross-border out. Switched personas to the target user and reran E1 (LLM 92% vs. rules 29% on unseen merchants). Found and fixed a parse-failure fallback. |

## Totals by phase

| Phase | Planned | Logged |
|---|---|---|
| Project selection and problem definition | 4 | 15 |
| Focused research and project design | 6 | 5 |
| Implementation | 20 | |
| Testing, evaluation, and iteration | 10 | |
| Documentation, log, and submission | 5 | |
| **Total** | **45** | **20** |
