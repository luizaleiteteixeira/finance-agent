**To:** Alex
**Subject:** Applied Agentic AI Independent Study: project description and implementation plan

Hi Alex,

I just saw your email about the Applied Agentic AI Independent Study, and I wanted to send you
both deliverables together: my project description and my implementation plan.

**Deliverable 1: Project description**

I keep hearing that young professionals have a hard time managing their finances, and I'm one of
them. I've started doing some customer research to understand the problem better. So far, people
tell me they give up on finance apps because the apps take too much manual work, and none of
them tell you what to actually do next.

My idea is an AI finance co-pilot that:
- tracks expenses across accounts and categorizes them automatically, asking only when it is
  unsure and learning from each correction;
- shows whether you are on track for a savings goal;
- suggests what to do next, with a short reason;
- answers questions like "can I afford this trip?";
- sends a short weekly summary, so there is no app to keep opening.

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
  1. Transaction categorizer and a rules baseline to compare it against.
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
- **Timeline and limits:**
  - midpoint update around week 4 with the evaluation evidence;
  - final artifact, delivery note, and 45-hour log in week 5;
  - because the data is synthetic, the project tests whether the agent is reliable, not whether
    people would adopt it.

Best,
Luiza
