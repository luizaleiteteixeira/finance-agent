# Security and privacy of the online version

The online version (https://finance-agent-luiza.vercel.app) stores real bank transactions of people who upload
their statements. This page lists what protects that data, what was reviewed, and what is still a known risk.

## Who can see what

| Data | Who can read it | Enforced by |
|---|---|---|
| The synthetic demo persona | anyone | it is synthetic and read-only (`GuestStore`) |
| My accounts, uploaded transactions and statements, decisions, memory rules, rules of thumb, plan, questions | only me | Postgres Row Level Security, forced, one policy per operation (`cloud/schema.sql`, `cloud/schema_v2.sql`) |
| My receipts (store, date, products and prices read from a photo), the store and product names I corrected, and my product groups | only me | the same forced RLS, own rows only (`cloud/schema_v6.sql`, `cloud/schema_v7.sql`, `cloud/schema_v8.sql`) |
| The database's current time (`keepalive()`, called once a day by a Vercel cron so the free project never pauses) | anyone | it reads no table (`cloud/schema_v9.sql`) |
| Today's total model spend across users | signed-in users (one number, no rows) | `app_spend_today()`, a deliberate SECURITY DEFINER function |

- The server holds **no privileged database key**. Every request carries the user's own access token; Supabase Auth
  checks it, and every query runs as that user, so a bug in the API cannot read another user's rows.
- **Proof** in the production database (`cloud/rls_proof.sql`, rolled back): user B read 0, updated 0 and deleted
  0 of user A's rows; inserting a row as A was refused by RLS; signed-out access was denied.
- The uploaded **PDF is never stored**: it is read in memory, and only the extracted transactions are saved, after
  the statement reconciles to the cent.
- **Delete my data** removes every uploaded statement, transaction, decision and rule of the user.
- A **receipt photo is never stored**. It is shrunk in the browser, read once by the model, and only what was read is
  saved. The schema has no field for personal identifiers, and the instructions say to leave them out. Before
  saving, the code also removes anything shaped like a CPF or a card number, so the made-up CPFs on the test
  receipts never reached a result (E10). Each receipt can be deleted on its own.
- Transaction descriptions go to OpenAI for categorization (the user's choice to upload); no other third party
  receives them.

## Review of 2026-11-07

| Risk found | Fix | Test |
|---|---|---|
| A rule pattern like `(a+)+$` could hang the server (ReDoS), and the demo accepted it **without signing in** | Patterns with a quantified group, nested quantifiers or back-references are refused; the app's own suggestions (escaped merchant prefixes) always pass | `tests/test_security.py` |
| A crafted PDF with huge lines of spaces could hang the statement parser; newer pypdf versions produce such lines (10,000+ characters) even from real statements | Padding is normalized (linear) and absurd lines are skipped before any regex runs | `TestHostileStatement` |
| Old PDF library (pypdf 5.1.0) reading files from strangers | Upgraded to 6.21.4; all 18 of my real statements still parse identically to `pdftotext` | manual check, documented in RESULTS |
| Database error messages can quote the rejected row (transaction text) and were written to the server log | Logs record only the error type and route | `TestErrors` |
| Unexpected internal errors were shown to the browser | Generic message; only the app's own messages (limits, refused statements) are shown | — |
| (2026-11-10) Uploads from any bank: OFX/QFX and CSV readers on untrusted files | Both are linear-time: OFX is read by simple tag matching with no DTD or entity processing (no XML parser, so no entity-expansion attacks); CSV uses the standard reader with its field-size limit, and oversized or malformed fields are refused; at most 5,000 transactions per file; dates and amounts range-checked | `tests/test_importers.py` (hostile OFX and CSV) |
| (2026-11-10) Exchange rates from an outside service | Only the Banco Central do Brasil's official PTAX API, over HTTPS, with a timeout; rates outside a plausible range are refused; if the rate can't be fetched the import is refused and nothing is saved (no guessed rate) | `TestBrazil` |
| Supabase's client script loaded from a CDN without an integrity check | Subresource Integrity hash; Content-Security-Policy (scripts only from the site and that CDN, data only to the site and Supabase, no framing) and `X-Frame-Options: DENY` | checked in production |

Already in place before the review: per-user daily limits (20 statement runs, 10 live questions), a whole-app daily
AI budget ($1), a 4 MB upload limit and 40-page limit, strict JSON schemas for every model answer, code-checked
evidence for AI-suggested rules, the HTML-escaping of every value shown on the page, and pinned dependency versions.

## Known risks (not fixed)

- **The project owner can see everything.** Row Level Security keeps users apart from each other, not from the
  database's owner: through the Supabase dashboard (or Claude Code working for me), I can read any user's rows.
  When debugging a tester's problem I looked only at category names and counts. Testers are told their data is
  private from other users and visible to me as the operator.
- **Sign-up without email confirmation**, so the demo is easy to try. Anyone can create many accounts; the per-user
  and whole-app limits bound the cost, not the number of accounts.
- **Password length** is Supabase's default minimum (6) on the server, although the page asks for 8.
- **Leaked-password protection** (checking new passwords against known breaches) is off; it is a Supabase Auth setting.
- **No "delete my account"**: users can delete all their data, but the login itself stays until removed by hand.
- **Prompt injection** in transaction text: the model is told to treat it as data, its answers are limited to a
  fixed list of categories, and confident answers on people and airlines are not filed without review; a crafted
  description could still mislabel that one transaction for its own user.
- **Compute abuse**: every request is bounded (timeouts, sizes, safe patterns), but the site has no IP rate limit.
