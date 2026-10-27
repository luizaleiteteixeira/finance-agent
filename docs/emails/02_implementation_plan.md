**To:** Alex
**Subject:** Applied Agentic AI Independent Study: implementation plan

*Draft to send next week. Update the progress and the numbers before sending.*

Hi Alex,

Here is the implementation plan for my independent study, the AI finance co-pilot I described
last week.

**Research questions.**
- **Primary:** How can course foundations make an agentic finance assistant more useful and
  reliable, and what evidence shows it?
- **Secondary:** Which problem matters most to the user? (My research points to manual work and
  a lack of direction.) Which design choices address it without unnecessary complexity? What do
  the tests show, and what remains limited?

**Data and sources.**
- All financial data is synthetic: a generator I wrote creates multi-account transactions with
  known answers. No real bank data or connections are used.
- To keep the evaluation honest, a separate test set uses merchants the system was never built
  against.
- Problem framing comes from my own customer research and product brief. Interviewee names are
  kept out of the repository.
- Technical foundations come from MBA 290T course material and my earlier course projects.

**Design: one idea from each course project.**
- **Insight pipeline:** LLM classification with a verifier and human golden labels, which
  becomes the transaction categorizer and the review queue.
- **Ms. Pac-Man agent:** learning from experience, measured on fixed test cases. Here that means
  accuracy should rise and the review queue should shrink as I correct the agent.
- **Networking tracker:** authentication and row-level security, so each user sees only their
  own data.
- **Local-model wiki:** a private mode that categorizes without data leaving the machine.
- **Custom LLM:** a fixed test set that is rerun on every version.

**Deliverables, organized by deliverable rather than by week.**
1. Scope, synthetic data, and a rules baseline (done).
2. LLM categorizer evaluated on unseen merchants (first version done).
3. My blind review of golden labels, a review queue, and memory from corrections.
4. Deterministic tools: cash flow, savings target ("on track / behind"), "can I afford this?"
   scenarios, and stale-data warnings.
5. Agent: a 30-second weekly digest and ranked next actions, using only numbers produced by the
   tools.
6. Web app with login, dashboard, review screen, digest, and scenario form.
7. Private mode and cost per user.
8. Delivery note, README, and the 45-hour log.

**Evaluation.**

| Test | What it measures |
|---|---|
| E1 | Categorization accuracy vs. a rules baseline on unseen merchants |
| E2 | Learning curve: accuracy and review-queue size as my corrections accumulate |
| E3 | Scenario and savings math checked against hand-computed answers; an LLM without tools as the comparison |
| E4 | Share of numbers in digests that trace to a tool output (target 100%) |
| E5 | Safety: refusing investment advice and money movement, ignoring instructions hidden in transaction text, and per-user data isolation |
| E6 | Local model vs. cloud model |
| E7 | Cost per user |

**Early result (E1).** On merchants the system had never seen:
- the rules baseline categorized 29% correctly and the LLM 92%;
- when the LLM filed a transaction on its own, it was right 99.7% of the time;
- 57 of its 59 errors went to my review queue instead of into the numbers.

**Timeline and limits.** I will send the midpoint update around week 4, with the evaluation
evidence, and submit the artifact, the delivery note, and the hours log in week 5. Because the
data is synthetic, the project tests whether the agent is reliable, not whether real users would
adopt it.

Best,
Luiza
