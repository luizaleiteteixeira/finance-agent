**To:** Alex
**Subject:** Applied Agentic AI Independent Study: implementation plan

*Draft for next week. Alex gave no format; the study form asks for "an implementation and
evaluation plan" with "sources and plan". The Risks section was not requested and can be cut.*

Hi Alex,

Here is my implementation plan for the independent study.

*Tools and sources:*
- Python and the OpenAI API for the AI parts, plus a simple web app for the review screen,
  charts, and checks.
- MBA 290T course material and the technical documentation for these tools.
- Synthetic transactions that I generate myself (no real bank data), so every result can be
  checked against a known answer.

*Steps and estimated hours:*

| Step | What I'll build | Hours |
|---|---|---|
| 1 | Problem definition, research, and design | 10 |
| 2 | AI categorization of expenses, compared against a simple rules-based approach | 5 |
| 3 | Review screen where I approve or correct categories, and the AI learns from my corrections | 5 |
| 4 | Charts of spending by category and month | 3 |
| 5 | "Does this fit?" check for planned expenses, and a savings-goal check. Code does the math; the AI explains the result. | 5 |
| 6 | Simple web app that puts it together | 2 |
| 7 | Testing, fixing what fails, and iterating | 10 |
| 8 | Documentation, hours log, and final submission | 5 |
| | **Total** | **45** |

*How I'll know it works:*
- The AI categorizes expenses more accurately than the rules-based approach, including for
  merchants it has never seen.
- Correcting a merchant once means it is filed correctly the next time.
- The "does this fit?" and savings-goal results match calculations I do by hand.
- The AI's explanations only use numbers the code produced, and never give investment advice.

*Risks:*
- **I'm new to this area.** I'm keeping the core small and adding extensions only if time
  allows.
- **AI mistakes.** Anything uncertain goes to my review screen, and the AI never does the math.
- **Synthetic data.** It tests whether the tool works correctly, not whether people would adopt
  it.

*Check-ins:*
- midpoint update around week 4;
- final project, delivery note, and 45-hour log in week 5.

Best,
Luiza
