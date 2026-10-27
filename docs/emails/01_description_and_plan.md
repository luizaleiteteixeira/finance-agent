**To:** Alex
**Subject:** Applied Agentic AI Independent Study: project description and implementation plan

Hi Alex,

I just saw your email about the Applied Agentic AI Independent Study, and I wanted to send you
both deliverables together: my project description and my implementation plan.

**Deliverable 1: Project description**

Young professionals have a hard time managing their finances. In my customer research (17
interviews and 13 survey responses), people told me they abandon finance apps because the apps
demand too much manual work, especially fixing miscategorized expenses. The apps also show what
was spent but never say what to do next. One line summed it up: "Tell me in 30 seconds if I'm
okay, and what to change."

My idea is an AI finance co-pilot that:
- tracks expenses across accounts and categorizes them automatically, asking only when it is
  unsure and learning from each correction;
- shows whether you are on track for a savings goal;
- suggests the next one to three actions, each with a short reason;
- answers questions like "can I afford this trip?";
- sends a 30-second weekly summary, so there is no app to keep opening.

I want to use this independent study to build a working prototype, designed mostly around what
I would want for myself. I'll build it with the concepts from MBA 290T:
- LLM classification checked against human-reviewed labels;
- tool-using agents, with all math done by code rather than the model;
- evaluation on data the system has never seen;
- a secure full-stack app where each user sees only their own data;
- a local model option for privacy.

I would love to hear your thoughts.

**Deliverable 2: Implementation plan**

- **Data:** synthetic multi-account transactions with known answers, so every result can be
  checked. There is no real bank data. A separate test set uses merchants the system was never
  built against.
- **Build steps:**
  1. Transaction categorizer and a rules baseline (first version done).
  2. Review queue where I approve or correct categories, which become memory for later months.
  3. Tools for cash flow, savings goal status, and "can I afford this?" scenarios.
  4. Agent that writes the weekly summary and suggests next actions, using only numbers from
     the tools.
  5. Web app with login, dashboard, review screen, and summary.
  6. Private mode with a local model, plus cost per user.
- **How I'll test it:**
  - categorization accuracy vs. the rules baseline;
  - whether accuracy improves and the review queue shrinks as I correct it;
  - whether every number in a summary traces to a tool;
  - safety: no investment advice, no moving money, and ignoring instructions hidden in
    transaction text;
  - data isolation between users;
  - cost.
- **Early result:** on merchants it had never seen, the AI categorized 92% of transactions
  correctly, compared with 29% for the rules baseline. When it was confident, it was right 99.7%
  of the time, and almost all of its mistakes went to my review queue instead of into the
  numbers.
- **Timeline and limits:**
  - midpoint update around week 4 with the evaluation evidence;
  - final artifact, delivery note, and 45-hour log in week 5;
  - because the data is synthetic, the project tests whether the agent is reliable, not whether
    people would adopt it.

Best,
Luiza
