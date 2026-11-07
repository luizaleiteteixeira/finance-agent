# Hours log (target: 45 hours)

Count only time spent on this independent study. Fill in hours yourself; Claude can draft the
activity lines from the work done in a session, but the hours must be your real time.

| Date | Hours | Phase | Activities and decisions |
|---|---|---|---|
| 2026-10 (dates to confirm), before 10-26 | 15 | Selection & problem definition | Customer research for this study, started when I learned I would do the independent study: interviews and conversations with young professionals, consolidating the findings into a research synthesis, and writing a product brief describing what I wanted to build. Originals kept private (they name interviewees); anonymized summary in RESEARCH.md. |
| 2026-10-26 to 2026-10-27 | 5 | Research & design | Chose the project and how to apply my MBA 290T projects. Thought through the step-by-step plan, scoped a small core with extensions if time allows, and wrote and revised the project description and implementation plan sent to my sponsor. |
| 2026-10-26 | 1.5 | Implementation / testing | (Built with Claude Code.) Created the repository and synthetic data generator (2 personas, 3 adversarial memos). Built the rules baseline and the GPT-6 Luna categorizer with a review queue driven by confidence. Built the E1 evaluation. Found that the dev-world score was inflated (rules 97%), so I added a held-out test world of unseen merchants: rules fell to 27%, the LLM held 91% with 98.8% precision on auto-filed rows and 61/69 errors caught by review. Fixed a JSON-parsing failure. Cost so far $0.035. |
| 2026-10-26 | 0.5 | Research & design | (With Claude Code.) Brought in my customer research and product brief. Wrote an anonymized summary (RESEARCH.md) and realigned scope and plan to the brief: savings target, ranked actions, scenarios, weekly digest, freshness warnings; card optimizer, budgets and cross-border out. Switched personas to the target user and reran E1 (LLM 92% vs. rules 29% on unseen merchants). Found and fixed a parse-failure fallback. |
| 2026-11-06 | 3 | Implementation & testing | (With Claude Code.) Decided to also test the tool on my own Bank of America data, kept private and local. Downloaded 6 months of statements (checking, savings, Visa). Built a PDF importer whose output reconciles to the cent with every statement (459 transactions). Ran the LLM categorizer ($0.01): 43% went to review. Answered the AI's grouped questions in two rounds; my answers became 31 memory rules and cut the review queue to 14. Found and fixed an over-broad rule, then added a preview that shows every change before a rule is saved. Built the review screen and reviewed the last 14 in about 6 minutes (agreed with the AI on 13). Added reimbursable, social and other categories, and merged coffee into dining. |

## Totals by phase

| Phase | Planned | Logged |
|---|---|---|
| Project selection and problem definition | 4 | 15 |
| Focused research and project design | 6 | 5.5 |
| Implementation | 20 | 4.5 (combined with testing: 1.5 on 10-26, 3 on 11-06) |
| Testing, evaluation, and iteration | 10 | |
| Documentation, log, and submission | 5 | |
| **Total** | **45** | **25** |
