# Week 1 scope confirmation

> The version actually sent is the simpler one in `emails/01_description_and_plan.md`
> (core plus extensions if time allows). This file keeps the fuller design for reference.

**Student:** Luiza Leite Teixeira · **Study:** Applied Agentic AI Independent Study (1 unit) · **Sponsor:** Alexandre Mas

- **Path and starting point:** A new project, built from scratch for this study. It reuses
  foundations from my MBA 290T projects: a secure full-stack app (auth and Postgres row-level
  security), LLM classification checked against human golden labels, tool-using agents, a local
  model, and fixed before/after evaluation sets.
- **Problem:** My customer research (17 interviews, 13 surveys) shows that time-poor young
  professionals abandon finance tools that need ongoing manual work (15/17), that their data is
  miscategorized, and that they want to know what to do next, not just what they spent (8/17).
  The core job is: "tell me in 30 seconds if I'm okay, and what to change."
- **Artifact:** A prototype finance agent on synthetic multi-account data that:
  - categorizes transactions with an LLM and asks me only when unsure; my answers become memory;
  - tracks one savings target with an "on track / behind" status;
  - ranks 1–3 next actions, each with a reason;
  - answers "can I afford this?" scenarios;
  - sends a 30-second weekly digest.

  Arithmetic runs in deterministic code.
- **Success criteria:**
  - Categorization beats a rules baseline on unseen merchants.
  - The review burden shrinks as corrections accumulate.
  - Digests contain zero numbers that tools did not produce.
  - The agent refuses investment advice and money movement, and ignores instructions injected
    into transaction text.
  - Each user sees only their own data.
- **Limits:** synthetic data and no real bank connections; tests reliability, not adoption.
