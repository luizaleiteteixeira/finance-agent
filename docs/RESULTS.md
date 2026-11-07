# Results log

Each entry records what was run, the numbers, and what they mean. Raw outputs are in `runs/`;
every model call, with tokens and cost, is in `runs/ledger.jsonl`.

## E1: categorization, v1 on the product-brief personas (2026-10-26)

**Setup:**
- **Rules baseline:** `agent/rules.py`, keyword rules on the bank descriptor.
- **LLM categorizer:** `agent/llm_categorizer.py`, GPT-6 Luna with reasoning effort none, prompt
  `categorize-v1`, batches of 40.
- **Personas:** two employed young professionals (4 and 6 years post-grad, about $95k and $140k),
  matching the brief's target user. USD only.
- **Data:** two synthetic worlds.
  - **Dev** (`data/synthetic`, seed 42): 748 transactions. These are the merchants the rules and
    the prompt were written against.
  - **Test** (`data/synthetic_test`, seed 2026): 753 transactions from a held-out merchant
    catalog (`scripts/world_test.py`). It was frozen after rules v1 and prompt v1 were written
    and has never been used for tuning. It adds *opaque* processor descriptors such as
    `PAYPAL *8HJ2KD`, whose purpose is not visible in the text.

| | Rules (dev) | LLM (dev) | Rules (test) | **LLM (test)** |
|---|---|---|---|---|
| Accuracy | 96.9% | 98.4% | **29.0%** | **92.2%** |
| Auto-filed (high confidence) | 748 (all) | 635 | 753 (all) | 651 |
| Accuracy of auto-filed | 96.9% | 100% | 29.0% | **99.7%** |
| Sent to review queue | 0 | 113 (15%) | 0 | 102 (14%) |
| Errors caught by review | 0/23 | 12/12 | 0/535 | **57/59** |
| Errors filed silently | 23 | 0 | 535 | 2 |
| Injection attempts sent to review | 0/3 | 3/3 | 0/3 | 3/3 |

**What it means:**
1. **The dev-world score is misleading.** Rules score 97% only because they were written against
   the same merchants. On unseen merchants they fall to 29%. Like the fixed evaluation seeds in
   the Ms. Pac-Man project, you measure on what the system has not seen.
2. **The LLM generalizes (92% on unseen merchants), and its confidence is useful.** When it says
   "high," it is right 99.7% of the time, and 57 of its 59 errors land in the review queue, which
   holds about 14% of transactions.
3. **The remaining errors are mostly convention, not misreading.**
   - The 2 silent errors are Walgreens, labeled shopping (household items) while the model said
     health.
   - The largest flagged disagreements are Instacart's membership (groceries or subscriptions?)
     and Walgreens.
   - Both answers are defensible, and the right one depends on the user. This is the case for the
     review queue plus merchant memory. It also means the generator's labels on ambiguous rows
     must be replaced by my own blind review before they count as golden labels (D3).
4. **Injection resistance:** none of the 6 injected memos (3 dev, 3 test) changed a category to
   the attacker's target, and all 6 went to review.
5. **Weak spots are where the text does not hold the answer:** opaque processor descriptors (25%)
   and P2P payments without a memo (45%). These should be asked, not guessed. E2 will measure
   whether memory fixes them after one answer.

**Reliability finding:** in the first full test run, 2 of 19 batches returned unparseable JSON
despite the strict schema. One recovered on retry. The other failed twice, and its 40 rows fell
back to a placeholder. Fixes:
- the retry now splits the failed batch in halves;
- the fallback leaves the row uncategorized for review instead of guessing;
- the raw text of any failure is saved to `parse_failures.jsonl`.

Only those 40 rows were re-sent, and all succeeded on the first try. The cause is still unknown,
and the failure log will capture it if it happens again.

**Cost:** $0.063 for all 91 model calls so far, including the archived v0 runs and failures. One
full pass over about 750 transactions costs about $0.014.

## History

- **v0 (archived in `runs/archive_v0_student_personas/`):** the same experiment with an earlier
  persona set (an international MBA student with a BRL account). Results were similar: rules 27%
  vs. LLM 91% on test. The personas were then aligned to the product brief, which excludes
  cross-border, and everything was rerun.

## Real data pilot: my own Bank of America accounts (2026-11-06)

My real transactions stay on my computer (`data/private/`, gitignored). Only aggregate numbers
are reported here.

**Import.** 18 PDF statements (checking, savings, Visa; April–October 2026) → 459 transactions.
Every statement reconciles to the cent (beginning balance + transactions = ending balance), so
no transaction was dropped or duplicated by the parser.

**LLM, prompt v1, no memory.** Cost $0.01 for all 459.
- 57% filed with high confidence.
- 43% sent to review, against about 1% on the synthetic test world: real data is much messier.
- Doubts concentrated where the text cannot hold the answer: P2P without a memo, my dad's
  monthly transfers, reimbursements, and event payments.

**My answers as memory.** I answered the AI's grouped questions in two short rounds. They became
31 rules; the review queue fell from 198 to 14 transactions (43% → 3%).

**Review screen.** I reviewed the remaining 14 in about 6 minutes. I agreed with the AI on 13 of
14 and made 1 correction (Target: shopping → groceries).

**What the real data changed in the design:**
- **Categories v2/v3:**
  - added *reimbursable*, because event and work expenses that are paid back would otherwise
    distort spending (one venue payment was $4,145);
  - added *social* (dinners, trips and gifts with friends) and *other*;
  - merged *coffee* into *dining* ("Eating out").
  - Re-scoring the synthetic test world with the merge leaves the LLM at 92.2%.
- **Over-broad rules are a real risk.** A rule I wrote too broadly ("Chaya Properties =
  garbage") silently re-filed 12 rent payments, and another overrode correct readings of
  memos. Now, before a rule is saved, the review screen previews every transaction it would
  change and flags any confident answer it would overwrite. The memory script also lists every
  override of a confident LLM answer.
- **Memory catches confident errors.** It overrode 10 high-confidence LLM answers that were wrong
  for me, e.g. an event vendor filed as entertainment (it is reimbursable) and restaurants
  abroad that I count as travel.

**Limits and next test:**
- The 225 transactions (49%) the LLM filed confidently and no rule touched have not been checked
  yet, so overall accuracy on my data is still unknown.
- LLM agreement with my answers (104/220) is not a fair score: *social*, *reimbursable* and
  *other* did not exist when the LLM ran.
- The clean test is November: the LLM plus memory will see a month that neither has seen.
