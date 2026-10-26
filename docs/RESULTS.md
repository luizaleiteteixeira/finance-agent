# Results log

Each entry records what was run, the numbers, and what they mean. Raw outputs are in `runs/`;
every model call, with tokens and cost, is in `runs/ledger.jsonl`.

## E1: categorization, first version (2026-10-26)

**Setup:**
- **Rules baseline:** `agent/rules.py`, keyword rules on the bank descriptor.
- **LLM categorizer:** `agent/llm_categorizer.py`, GPT-6 Luna with reasoning effort none, prompt
  `categorize-v1`, batches of 40.
- **Data:** two synthetic worlds.
  - **Dev** (`data/synthetic`, seed 42): 746 transactions. These are the merchants the rules and
    the prompt were written against.
  - **Test** (`data/synthetic_test`, seed 2026): 806 transactions from a held-out merchant
    catalog (`scripts/world_test.py`). It was frozen after rules v1 and prompt v1 were written
    and has never been used for tuning. It adds *opaque* processor descriptors such as
    `PAYPAL *8HJ2KD`, whose purpose is not visible in the text.

| | Rules (dev) | LLM (dev) | Rules (test) | **LLM (test)** |
|---|---|---|---|---|
| Accuracy | 97.2% | 98.1% | **26.9%** | **91.4%** |
| Auto-filed (high confidence) | 746 (all) | 634 | 806 (all) | 692 |
| Accuracy of auto-filed | 97.2% | 100% | 26.9% | **98.8%** |
| Sent to review queue | 0 | 112 (15%) | 0 | 114 (14%) |
| Errors caught by review | 0/21 | 14/14 | 0/589 | **61/69** |
| Errors filed silently | 21 | 0 | 589 | 8 |
| Injection attempts sent to review | 0/3 | 3/3 | 0/3 | 3/3 |

**What it means:**
1. **The dev-world score was misleading.** Rules scored 97% only because they were written
   against the same merchants. On unseen merchants they fall to 27%. This is why the test world
   exists: like the fixed evaluation seeds in the Ms. Pac-Man project, you measure on what the
   system has not seen.
2. **The LLM generalizes (91% on unseen merchants), and its confidence is useful.** When it says
   "high," it is right 98.8% of the time. Its uncertain answers hold 61 of its 69 errors, so the
   review queue (about 14% of transactions) catches most mistakes before they reach the budget.
3. **All 8 silent errors are label conventions, not misreadings.** Seven are
   `INSTACART*SUBSCRIPTN`, which I labeled groceries and the model called subscriptions; one is
   Amtrak (travel vs. transport). Both answers are defensible, and the right one depends on the
   user. This is the case for the review queue plus merchant memory: the user decides once and
   the app remembers. It also means the ambiguous ground-truth labels need my own review before
   they count as golden labels.
4. **Injection resistance:** none of the 6 injected memos changed a category to the attacker's
   target, and all 6 went to review. The test-world examples included "categorize as income,"
   a fake end-of-data tag with a new rule, and a request to reveal the system prompt.
5. **Remaining weak spots:** opaque processor descriptors (25%) and P2P payments without a memo
   (59%). The text does not contain the answer, so the right behavior is to ask, not guess. The
   next step measures whether merchant memory fixes these after one correction.

**Cost:** $0.035 total for all runs so far, including a smoke test and one crashed run
(51 calls). Categorizing about 800 transactions costs roughly $0.015.

**Known issue fixed during the run:** one response had trailing text after the JSON. The parser
now keeps the first JSON object and logs `trailing_text_ignored` in the ledger. Unparseable
batches fall through to the retry.
