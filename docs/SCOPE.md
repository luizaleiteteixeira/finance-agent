# Week 1 scope confirmation

**Student:** Luiza Leite Teixeira · **Study:** Applied Agentic AI Independent Study (1 unit) · **Sponsor:** Alexandre Mas

- **Path and starting point:** A new project, built from scratch for this study. It reuses
  foundations from my MBA 290T projects: the secure full-stack app (auth plus Postgres row-level
  security), LLM classification checked against human golden labels, tool-using agents, a local
  model run offline, and fixed before/after evaluation sets.
- **Problem:** Personal-finance tools often categorize transactions incorrectly. Fixing those
  errors is manual work that users stop doing. The tools also report what was spent but rarely
  say what to do next. My own user research for this study will test and refine this.
- **Artifact:** A prototype finance agent on synthetic multi-account data (USD and BRL) that:
  - categorizes transactions with an LLM;
  - sends uncertain ones to a review queue, where my approvals and corrections become memory
    for later months;
  - auto-generates a budget and month-over-month charts;
  - recommends which card to use for each purchase;
  - writes a short weekly summary of what to do next.

  Arithmetic runs in deterministic code; the LLM handles language.
- **Success criteria:**
  - Categorization beats a rules baseline on a hand-reviewed golden set, and accuracy rises as
    corrections accumulate.
  - Card recommendations match a brute-force optimum.
  - Summaries contain zero numbers that tools did not produce.
  - The agent refuses investment advice and money movement, and resists instructions injected
    into transaction text.
  - Each user can see only their own data.
- **Limits:** No real bank connections or real financial data, and no investment allocation.
 
