**DRAFT: not sent. Review, edit and send yourself.**

**To:** Alex
**Subject:** Independent Study (Applied Agentic AI): where the finance agent is, and a request for feedback

Hi Alex,

I hope you're doing well. I hadn't heard back about the independent study, so I kept building, and I wanted to
share where it is. I've now logged 47 hours, a bit over the 45 planned, and I'd love your feedback while there's
still time to act on it.

**What it is:** a personal-finance agent that files every bank transaction into a category, asks me only when
it's unsure, learns from each answer, and helps me decide (for example, "does this trip fit?"). Every number
comes from code, never from the model.

- Live app (a made-up demo persona, no account needed): https://finance-agent-luiza.vercel.app
- What I learned using it on my own statements (redacted): https://finance-agent-luiza.vercel.app/story
- README with a 15-minute walkthrough, results and documentation: the GitHub repository is private. If you send me
  your GitHub username, I'll add you.

**Results so far**
- **Accuracy:** on merchants it never saw, the AI files 90% correctly, against 27% for a keyword baseline.
- **Less work:** with memory, the share of transactions it asks me about falls from 14% to 2–3% by the third month.
- **No silent mistakes on my own statements:** confident mistakes went from 16 to 0 after a guardrail and
  learning from my answers.
- **Numbers from code, not the model:** all 30 agent answers trace every number to the code. Without tools, the
  same model's dollar amounts were off by about $1,400.

**One change from my plan:** besides synthetic data, I'm using my own statements, kept private: on my computer or
in my own account, never in the repository.

**User tests:** my father uses it with Brazilian banks (in reais, converted at the Central Bank rate). His
feedback led to about 15 fixes and two new features: charts you ask for in your own words, and reading
grocery receipts. I'm now asking a few more people to test it.

**MBA 290T concepts I used**
- **Structured outputs, golden labels, verifiers and cost tracking** (Spotify pipeline): the categorizer, my blind
  test labels, and a checker for every number in AI text.
- **Learning from experience over episodes** (Ms. Pac-Man): each month is an episode; my answers become memory.
- **Retrieval with embeddings (RAG)** (Personal wiki): for stores it has never seen, the AI gets my most similar
  past answers as examples. Measured on my own statements: accuracy on new stores rose from 43% to 53%.
- **A local model for private data** (Personal wiki): an offline mode with a local model.
- **Baselines and a frozen test set** (Custom LLM). I also decided against fine-tuning, and the README explains why.
- **Auth and per-user isolation** (Networking tracker): sign-up, Postgres Row Level Security and Vercel.
- **Tool-using agents, guardrails against prompt injection, and human-in-the-loop review.**

**Where I'd value your feedback**
1. Does this scope and depth match what you expected for the study?
2. Should I spend the remaining time on more user tests or on a deeper evaluation (for example, a month of my
   statements the system hasn't seen)?
3. Is there anything you'd like the final delivery note to include?

Happy to walk you through it in 15 minutes if that's easier.

Best,
Luiza
