# User research summary (anonymized)

Source: my customer research synthesis and product brief: 17 interviews with usable notes and 13
survey responses. The original documents stay private because they name interviewees. Below,
interviewees are referred to by role only.

## What the research says matters

| Finding | Strength | Design consequence here |
|---|---|---|
| Convenience: people abandon tools that need ongoing manual work | 15/17 strong; the only hypothesis that passed the pre-set validation criteria | Weekly **push** digest; the review queue must be small and shrink over time |
| Data is incomplete and **miscategorized**, and fixing it is manual | 6/17; one interviewee spends ~30 min/month fixing categories | Categorizer plus review queue plus merchant memory (E1, E2) |
| "Tell me what to do next, not just what I spent" | 8/17, all unprompted | 1–3 ranked actions, each with a one-line reason |
| Scenario modeling ("can I afford this trip?") | 5 people across 4 interviewers, unprompted | Scenario tool: impact on the next 6–12 months and on the savings target |
| Push, not pull | 4 interviewees described the delivery model | The digest is the product surface, readable in 30 seconds |
| Trust and reliability are the adoption gate | Few mentions, but each was a reason to churn | Data-freshness warnings; numbers must trace to tools (E4) |

## Product brief: in and out of the MVP

**In:**
- auto-categorization;
- weekly digest (one status line, the top 3 changes, one action);
- a single savings target with an "on track / behind" status;
- ranked "what should I do" actions (accept, snooze, or dismiss);
- scenario modeling.

**Out, with the brief's reasons:**
- card-rewards optimization: 0 of 6 employed interviewees raised it;
- user-maintained and auto-generated budgets: rejected on principle or because of the labor;
- cross-border accounts and couples view: narrow segments;
- free-form AI chat: added only after the core loop works;
- investment advice: regulatory exposure, framed as "guidance, not advice";
- peer benchmarking: weakest signal.

**Target persona:**
- employed, 3–7 years post-grad, roughly $80k–$150k;
- several cards and accounts;
- has abandoned at least one finance tool.

**Caveat from the research itself:** only 6 of 17 interviewees are employed, so the persona is a
best guess.

## What this study can and cannot test

This study tests whether the agent's **mechanics are reliable**:
- categorization accuracy and review burden;
- faithful numbers;
- refusals and safety;
- data isolation.

It does not test **adoption**: whether real users trust the agent or keep using it. That would
need real accounts and users, which are out of scope.
