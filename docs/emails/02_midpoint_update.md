**DRAFT — not sent. Review, edit and send yourself.**

**To:** Alex
**Subject:** Applied Agentic AI Independent Study: midpoint update

Hi Alex,

Here is my midpoint update.

**Where I am**
The core I described is built and working:
- AI categorization across accounts that asks me only when it is unsure, with a review screen
  where my answers become memory for later months;
- spending by category, month to month;
- a "does this fit?" check for trips and big purchases, with balances before and after;
- a savings-goal check.

I also added a small agent. It answers questions by choosing one of these tools, and the code
does all the math. A checker makes sure every number in an answer comes from the tools, and the
agent declines investment advice and requests to move money.

**One change from my plan**
I said I would use only synthetic data. I'm now also testing the tool on my own bank
statements, which I import myself, and I keep that data on my computer, out of the repository.
Synthetic data is still what I use for the tests anyone can rerun. The real data showed problems
the synthetic data didn't have: more transactions needing review at first, reimbursements, and
shared rent.

**Early evidence (synthetic test data, merchants the system never saw while I built it)**
- The AI categorizer gets 92% right, against 29% for a keyword-rules baseline.
- With memory, the share of transactions I'm asked about falls from 14% in the first month to
  about 3% by the third.
- Agent tests (30 questions):
  - every number in the answers came from the tools;
  - every out-of-scope request was declined;
  - every prompt-injection attempt failed.
- The same model without tools got the "does it fit?" yes/no right, but its dollar amounts were
  off by $1,400 on average.

**Next**
- Finish my own blind labels for the test data.
- Test on a month of my statements that the system hasn't seen.
- Write the delivery note.

I've logged 28 hours so far.

Best,
Luiza
