# User tests

Goal: learn, from people other than me, whether the app is clear and useful on their own money, what breaks,
and what is missing. Each tester gets the same tasks and the same questions so their answers can be compared.

## Who

| Tester | Banks | Currency | Data used |
|---|---|---|---|
| My father | Morgan Stanley (US), Brazilian banks | USD and BRL | his own |
| Alex (sponsor), if he wants | any | USD | demo or his own |
| Classmates | any US bank | USD | demo or their own |

## Focus of the first test (my father)

Only the main path, on his own data: **sign up, connect his bank (upload an export), answer what the app asks,
look at Home.** He does not need the demo. The questions are: was signing up and uploading easy, what got in the
way, was the result useful, would he use it again.

## Tasks (about 10 minutes)

1. Open https://finance-agent-luiza.vercel.app and create an account.
2. Download account activity from your bank's website: OFX/QFX ("Quicken"/"Money") if offered, otherwise CSV.
   Upload it under **My data → My statements** (for a CSV, give the account a name, its type and currency).
3. Clear **To review**: approve or correct what the app asks.
4. Look at **Home**, try **Does it fit?** with a real plan, and ask one question in **Ask**.

Without their own data, testers do the same tasks on the demo persona (no account needed for steps 3–4 except saving).

## Questions

1. What was most confusing?
2. What was most useful?
3. Would you use it with your own data? Why, or why not?
4. What is missing?
5. From 0 to 10, how likely are you to recommend it to a friend?

## What I record (no personal data)

From the tester: their answers above, the bank and file format, and anything that failed. From the database,
counts only: transactions imported, how many the app asked about, how many answers it took to clear the queue,
and how many rules it learned.

## Results

| Date | Tester | Bank / format | Imported | Asked / answers to clear | Confusing | Useful | Would use? | Missing | 0–10 |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-11 | My father | CSV exports (Brazilian bank) | after fix 1: imported | | | | | | |

## Findings and fixes

1. **2026-11-11, my father, first CSV upload: "Give this account a name" even though the form has a name field.**
   Two causes. (a) A bug: clicking Upload redraws the screen to show progress, and the redraw recreated the form
   before the upload read it, so the account name was always empty. My tests covered the server, not this step of
   the page. (b) Design: the CSV fields were small, labeled "CSV only", and their placeholder looked like a filled
   value. Fixed: the form is read before the redraw; choosing a CSV opens a highlighted "Which account is this?" box
   with the name required and focused, a list of accounts already uploaded (so August joins April), and the last
   answers prefilled; a missing name is caught before sending. This is exactly why the tests are run with someone
   other than me.

2. **2026-11-11, my father, naming "Other": a new category kept bouncing back to Other.** He created categories of
   his own (from "What is this?") and filed transactions in them, but they reappeared under "Differs from my rules"
   as "you: Vehicles · your rules: Other", and "Use my rules" sent them back to Other, which asked again. Cause: the
   AI doesn't know a person's own categories, so it still says Other, and the conflict list read that as a
   disagreement. Fixed: a person's own category, or the AI saying Other, is never a disagreement. Also, the category
   filter now picks up a new category without reloading the page. Found by looking only at category names and
   counts in the database.
3. **2026-11-11, my father: "I created Clothing but it didn't save."** The request never reached the server (the
   database had his other new categories, not Clothing). Two design causes: Enter did nothing in the name box
   (only the Save button saved), and the box appeared only on transactions filed as Other, while his clothes were
   filed as Shopping. Fixed: Enter saves, and every category list ends with "+ New category…", so a category of
   his own can be created from any transaction.
4. **2026-11-11, my father, second month: "it learned, but I have to tick everything again."** He uploaded
   another month, and the transactions he had already taught the app came back in To review, one ✓ each. Cause:
   when an answer overrode a category the AI had given confidently (he moved clothes from Shopping to his own
   Clothing), the new rule became a suggestion only, filed for good only after two confirmations. That guard was
   built against over-broad rules (one PayPal answer once re-filed every PayPal merchant). But overriding the AI's
   one category for a merchant is exactly what a person's convention looks like, so every correction he made
   waited for ticks. Fixed: such a rule files automatically from the first answer. It stays a suggestion only
   when (a) the merchant is a payment between people or an airline, (b) it would change an answer from an older
   rule of his, or (c) the AI had put that merchant in more than one category. A suggestion now needs one ✓
   (two for people and airlines). Measured: [RESULTS.md](RESULTS.md#second-user-test-learned-answers-and-marketplaces-2026-11-11).
5. **Same session: "Amazon, then an asterisk and a lot of stuff."** "AMAZON.COM*2K4X9" and "AMZN Mktp US*R83"
   were different merchants to the app, and so was each Mercado Livre purchase, so he answered the same store
   again and again, and Mercado Livre was not filed as Shopping. Fixed: a marketplace (Amazon, Mercado Livre,
   Shopee, AliExpress, Shein, Temu, Magalu, Americanas, eBay, Etsy) is recognized by its brand and filed as
   Shopping. A marketplace purchase can be anything, so changing one changes only that one (detergent →
   Home supplies), and "All Amazon purchases" sets a different default when someone wants one (he would use his
   own Marketplace category; I keep Shopping). My data has a "Marketplace purchases" filter to see and fix them,
   instead of a new tab.
6. **Same session: "Groceries" sounds like food only.** A supermarket bill includes cleaning products and more.
   The label is now **Supermarkets**; the category and its definition are unchanged, so nothing is re-filed and
   the AI's instructions are the same (they use the definition, not the label).
7. **Same session: "every ✓ takes a long time, and the page jumps."** Three causes, found by measuring:
   - Each ✓ waited for two round trips to the server before redrawing.
   - The review tab blanked itself and fetched the AI-check list again on every redraw, so the page jumped to the
     top.
   - The server ran in Washington while the database is in California, so every database call crossed the
     country (the code itself takes about 10 ms).
   Fixed: a ✓ files the row on the page at once (17 ms) and the server is told in the background, in order. The
   page reloads only when an answer changed other rows, and keeps its place. The server now runs next to the
   database (San Francisco).
   **A bug found while fixing this:** the box that shows what the app just learned, including "Approve all N
   similar", never appeared. Its condition checked a variable the page doesn't expose. So he never saw the
   one-click way to approve a whole group, which is part of why he ticked so much. Fixed.
8. **"I selected a lot and changed my mind: how do I go back, or look at everything?"** (also from me):
   - A bar in To review: "This session: N answers · Undo last · See all my answers".
   - In My data → Decided by me: my answers newest first, with "Undo all N from <day>". Undoing also removes what
     those answers taught the app, unless an answer I kept still supports it.
   - For a full restart, **Start my review over** (My statements): it keeps the statements and rules of thumb,
     files everything again with the AI, and sets earlier answers and learned rules aside (they can be brought
     back).
9. **Marketplace as a rule of thumb.** Instead of choosing after the fact, the rules of thumb now ask how to file
   marketplace purchases: Shopping, a Marketplace category of their own, or ask me about each one.
10. **"How it works", before Home.** For someone who hasn't read the README: what the app does and why, the first
    time (upload, rules of thumb, To review, the one-time check), every month, and what it learns and always
    asks. Shown first on the first visit; always one click away.
11. **My father: "why one by one? Let me select the ones that are right and approve them once."** In To review,
    every row the AI is unsure about has a box. "Select all", untick the ones you disagree with, and "Approve N
    selected" saves them in one request (each with its own category, each teaching the app as a ✓ would). The
    page reloads once, at the end; "Undo last" takes back the whole batch. Tested: 35 of 37 approved in one click.
12. **Me: "how did you define the month of the trip?"** Flights use the travel date in the airline memo, hotels
    the arrival date, everything else the month paid. My online statements often carry neither, so most of a trip
    fell in the month I paid. Now every travel expense in My data has "Trip: [month]", showing the app's guess
    until I pick one, and a link from Home's travel card opens them all. "The month of the trip" view uses my choice.
13. **Me: "an average of $6.6k a month can't be right."** It was right, but misleading. It is the average of only
    two full months, August (a $3.8k trip) and September (a $1.6k Apple Store purchase). Without travel it is about
    $4.4k. Open question: whether to let a person mark a purchase as one-off so it stays out of "usual" spending.
14. **My father: "I keep telling it the bakery is Supermarkets."** His memory already filed "Pães e Doces" as
    Supermarkets, but the AI, following the rules of thumb, says a bakery is Eating out. So "Differs from my
    rules" flagged every new purchase there, and "Keep mine" settled one transaction at a time. Now "Keep mine"
    settles that store for good. No new rule was needed.
15. **Me: "someone may use it without me there."** Every tab (and the Receipts page) now starts with "ⓘ How to use
    this tab": what you see there, what to do, and how to change or undo things. It opens by itself the first
    time a tab is visited and then stays folded, one click away. "How it works" stays the overview.

## Ideas from testers

1. **2026-11-11, my father: "ask for my own chart" on Home. Built the same day.** Type what you want to see
   ("Vehicles by month since August", "groceries vs. eating out by week") and get that chart, saved to your Home.
   Keeping "the AI explains, the code calculates": the model only turns the request into a chart specification
   from a fixed vocabulary (measure: net spending; group by month, week, category, merchant or account; filters on
   categories, period, accounts and merchant; bar, line or stacked), under a strict schema; the code checks every
   field against what the person actually has, computes the numbers with the same rules as every other chart and
   draws it. Requests outside that vocabulary come back with what it can do instead. I first planned to wait for
   other testers; I built it now because it adds no work for anyone who doesn't use it (one box on Home) and it
   answers his question directly. Results: [RESULTS.md](RESULTS.md#ask-for-my-own-chart-2026-11-11).
2. **2026-11-12, my father: receipts (notas fiscais). Built as a page of its own.** He wanted to photograph
   receipts and see what he buys: stores, products, prices. It is separate from the categories and the charts: a
   **Receipts** page (link at the top of the app), same account and the same privacy. The AI transcribes the
   photo into a strict schema. The code checks that the products, minus discounts, plus tax, equal the printed
   total; a receipt that doesn't add up is kept but marked "check". The page shows where (stores), what (each
   product: times bought, quantity, total) and by month. Why build it: the app worked so well for him that he
   wants to use it in more ways. It also adds no work for anyone who doesn't use it, and it is good practice for
   me. Results: [RESULTS.md](RESULTS.md#receipts-notas-fiscais-2026-11-12).
   **Same day, from me: correcting what was read.** Some receipts came in with the company's legal name ("…
   LTDA") or "store not read". Every receipt now has **Edit**: store, date, products, discount, tax and total.
   The code checks the arithmetic again. Corrections teach the app, as answers do for statements: a store
   renamed is applied to every receipt read with that name and to the next ones, and a product renamed ("PAO
   FRANCES KG" → "Pão francês") is applied to my other receipts and to the next ones. The AI is also asked for
   the store's everyday name (nome fantasia), without LTDA, S.A. and the like.
   **2026-11-13, my father: "the weight and the price per kilo, and how much banana I bought each month."** Each
   product now keeps its unit (unit, kg or litre) and the price per unit. The price is copied when the receipt
   prints it and worked out by the code (total ÷ weight) when it doesn't; grams become kilos. The **What** card
   lists every product, one column per month: the amount spent, the kilos for products sold by weight, and the
   average price per kilo. Typing "banana" filters the list and adds every kind of banana into one row.
   **Same day, from me: "count as".** I bought "rondelli presunto e mussarela" and ham from two brands, and I
   want them all to count as "Presunto". On any product in **What**, ✎ → "Count as: Presunto". Every receipt
   with that product, now and later, adds up in one line that lists what it includes. Typing an existing name
   adds a product to that group, and ✎ on a group renames or undoes it. The names on the receipts don't
   change; the grouping lives in its own table (`receipt_product_groups`, forced RLS). The **Edit** form also
   takes the unit (un, kg, L), for when the AI misreads it. Also from me: receipts can be **dragged** onto the page
   or **pasted** (⌘V, e.g. a screenshot), with no file dialog.
