**To:** Alex
**Subject:** Applied Agentic AI Independent Study: project description and plan

Hi Alex,

I just saw your email. Yes, I'm enrolled in the Applied Agentic AI Independent Study for Fall B.
Below are my project description and a short implementation plan.

**Project description**

I keep hearing that young professionals have a hard time managing their finances, and I'm one of
them. I've started doing some customer research to understand the problem better. So far, people
tell me they give up on finance apps because the apps take too much manual work, and the apps
don't help them decide anything.

My idea is to build a prototype of an AI finance assistant, designed mostly around what I would
want for myself. The core would be:
- expense tracking across accounts, categorized automatically by AI, asking only when it is
  unsure and learning from each correction;
- a visual breakdown of where the money goes, compared month to month;
- a way to check whether a planned expense, like a trip, fits, showing balances before and after;
- a way to check whether I'm on track for a savings goal.

I'm still new to this area, so I'm keeping the core small. If time allows, I'd like to extend it
as I learn, for example with a short weekly summary or suggestions of what to do next. I'll build
it using the concepts from MBA 290T: LLMs, agents that use tools, and evaluation.

I would love to hear your thoughts.

**Implementation plan**

*What I'll build, in order:*
1. AI categorization of expenses, compared against a simple rules-based approach. I'm starting
   here because everything else depends on the categories being right.
2. A review screen where I approve or correct categories, so the AI learns from my corrections.
3. Charts of spending by category and month.
4. A "does this fit?" check for planned expenses and a savings-goal check. The code does the
   math, and the AI explains the result.
5. A simple web app that puts it all together, then extensions if time allows.

*How I'll test it:*
- whether the AI categorizes expenses better than the rules-based approach, including for
  merchants it has never seen;
- whether the "does this fit?" and savings-goal results match calculations done by hand;
- whether the AI's explanations use only the real numbers and avoid investment advice.

*Sources and data:*
- MBA 290T course material and the documentation for the tools I'm using (Python and the OpenAI
  API).
- Synthetic transactions that I generate myself, with no real bank data, so every result can be
  checked against a known answer.

I'll send a midpoint update around week 4, and the final project, delivery note, and hours log
in week 5.

Best,
Luiza
