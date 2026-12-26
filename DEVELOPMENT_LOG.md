# Development Log

Newest milestone first.

## Pending

- [ ] Review the branch `feature/full-stack-app` and merge it into `main` through a pull request
- [ ] Choose hosting, set up HTTPS and the production `.env`, then create the real engineer account
- [ ] Add the rooms and their photos to each real project; projects without their own 3D model show the demo model
- [ ] Decide whether to add password recovery by email or SMS (today the engineer resets client passwords)
- [ ] Decide on automatic backups of `db.sqlite3` and `media/`
- [ ] Optional: export transactions to Excel or PDF; English interface

### Phase 1: financial features (branch `feature/finance-phase-1`)

One feature at a time, with the owner's review after each:

- [x] 1. Activity history
- [x] 2. Quick entry by typing or phone dictation
- [x] 2b. Expense items (بنود), suggested descriptions, and percentage or fixed fee per project (asked for by the owner)
- [x] 3. Receipt photos
- [x] 3b. Fill the expense from the receipt photo (asked for by the owner)
- [x] 3c. Apartment rooms with photos (asked for by the owner)
- [x] 3d. Stage status decided by the engineer (asked for by the owner)
- [ ] 4. Client statement and payment receipts
- [ ] 5. WhatsApp reminders
- [ ] 6. Backup export
- [ ] Before deployment: compare Google Cloud with a free host that needs no card and allows commercial use, and wait for the owner's choice
- [ ] At deployment: the production activity history starts empty, without the trial entries (new database, no copy of the local one)
- [ ] Before removing demo data: show the owner the list, take a backup and wait for approval

## Completed

### 2026-12-26: Spending page for the client (branch `feature/finance-phase-1`)

- [x] `/me/spending/`: total spent, then each item with its entries (text, date, amount). Asked for by the owner, replacing the earlier rule that clients never see expenses
- [x] A switch per project in its edit page. Existing projects without a contract value were opened by migration projects 0008; a closed page returns 404
- [x] Notes, expense receipts, payment method, net cash and the company percentage stay hidden
- [x] 3 new tests, 177 in total; checked at phone width

### 2026-12-26: Balance after the supervision percentage (branch `feature/finance-phase-1`)

- [x] For a project with a percentage, the project header shows what is left after it, next to the net cash figure; clients do not see it
- [x] 1 new test, 174 in total

### 2026-12-26: Optional area and address (branch `feature/finance-phase-1`)

- [x] A project can be saved without an area or an address; screens leave them out instead of showing a guess (migration projects 0007)
- [x] The owner's real projects were entered in the local database from Excel files after a backup, and totals match the files. Their data is not in this repository
- [x] 1 new test, 173 in total

### 2026-12-26: Stage status decided by the engineer (branch `feature/finance-phase-1`)

- [x] Each stage has three buttons on the project page: لسه، شغالين، خلصت. Several stages can be under way together, and the client sees exactly that state
- [x] Start and end dates are filled on the press and can be corrected; an unknown date stays empty
- [x] Overall progress stays in the engineer's hands; when it contradicts the finished stages, a suggested figure is offered
- [x] Migration projects 0006 keeps the state that was shown before; old rows compared with the backup, identical
- [x] 9 new tests, 172 in total; checked in Chrome at phone and laptop width
- [x] Local data: demo and trial projects, money, photos, clients and activity history removed after the owner approved the list (backup `20261226-before-clean-start`)

### 2026-12-26: Apartment rooms with photos (branch `feature/finance-phase-1`)

- [x] `/projects/<id>/rooms/`: add a room by a ready name or a typed one, tap its place on the model, upload several photos at once, choose the type (قبل البدء، أثناء الشغل، التصميم، بعد التسليم), the cover, the order and what the client sees
- [x] Client: pressing a room opens its photos, with swiping and arrows. A room with no visible photos is not mentioned; photos without a room stay in a gallery below
- [x] Migrations projects 0004 and 0005: each photo that had a label on the model became a room. Compared with the backup: no photo or old row changed
- [x] Deleting a room keeps its photos; a photo cannot be put in another project's room
- [x] Checked in Chrome at phone width; 13 new tests, 164 in total
- [ ] Not tested on the owner's iPhone
- [ ] Later, if the owner wants: before and after comparison per room, room status, client comments

### 2026-12-26: Reading receipt photos (branch `feature/finance-phase-1`)

- [x] `/transactions/receipt/`: take a photo, it is read inside the browser, the card is filled, and nothing is saved before confirmation
- [x] Each photo is read twice, as taken and with shadows evened out. A figure is used only if the readings agree; amount and date always carry a "check it" note
- [x] Checked in Chrome with a made-up receipt: the printed version at a 3° angle with shadow and blur was read correctly. With a handwriting font only the date was read and the amount stayed empty
- [x] Reader files are served by the app; the production static build was tested
- [x] No database change; 10 new tests, 151 in total
- [ ] Not tested yet with real receipts or on the owner's iPhone (speed and accuracy)

### 2026-12-26: Receipt photos (branch `feature/finance-phase-1`)

- [x] Take or choose a photo in the expense dialog, the expense form, each quick entry card, or for a saved expense in one tap
- [x] The browser shrinks photos before upload (longest side 1800 px, JPEG); in Chrome an 8.7 MB test photo became 469 KB
- [x] The server checks that a file really is an image or a PDF, not only its name
- [x] Warning before saving an expense with the same project, amount and date; saving it anyway takes a second press
- [x] `/transactions/no-receipt/` lists expenses with no receipt, by project, with a photo button on each
- [x] Attaching a photo is in the activity history; clients cannot open expense receipts
- [x] No database change; 12 new tests, 141 in total
- [ ] Not tested on a real iPhone camera yet

### 2026-12-26: Optional contract value (branch `feature/finance-phase-1`)

- [x] A project can be saved with no contract value. The remaining amount, paid percentage and price per metre are then hidden for the engineer and the client, instead of showing 0
- [x] No automatic payment schedule or stage budgets without it; both can be added by hand
- [x] Migration `projects.0003_optional_contract_value` changes no existing row

### 2026-12-26: Expense items and company fee (branch `feature/finance-phase-1`)

- [x] 21 items (بنود) agreed with the owner; every new expense needs one, next to the existing type (materials, labor, transport, equipment, other). Older expenses stay without an item until one is chosen
- [x] Suggested descriptions (البيان) that change with the item: tap to add, tap again to remove, or type freely
- [x] Items, suggestions and quick entry words are edited at `/transactions/keywords/`; an item with expenses can be renamed but not deleted
- [x] Quick entry fills the item too: "تحت حساب السباك 5000" is plumbing, labor. Two different items in one entry are left for the engineer to choose
- [x] Project page: spending per item, split into materials and labor. Transactions page: filter by item, or by "بدون بند"
- [x] Each project is paid by a profit percentage or a fixed amount. The choice is required for new projects and never shown to the client
- [x] Migrations `finance.0004_expense_items` and `projects.0002_company_fee` only add tables, columns and words; every existing row was compared with the backup and is unchanged
- [x] 19 new tests, 125 in total
- [x] The owner kept the percentage on expenses

### 2026-12-26: Quick entry (branch `feature/finance-phase-1`)

- [x] Text box "اكتب أو قول المصروف" on the dashboard, the expense page and `/transactions/quick/`; the phone keyboard does the dictation, no audio is recorded
- [x] Local rules parser: several entries in one text, Arabic and Western digits, spoken Egyptian numbers, relative and written dates in Cairo time, categories, payments, methods
- [x] Missing or unclear fields stay empty, highlighted, with a reason; an unknown project name selects nothing, and similar names are offered as buttons
- [x] Editable draft cards; records are saved only on confirmation, all or nothing, and once per page even if confirmed several times at the same moment
- [x] Saved through `finance/activity.py`, so every record is in the activity history, with the original text
- [x] A client saved in English letters (Ahmed Hassan) is offered as a choice when the name is said in Arabic (أحمد حسن)
- [x] A payment is recognized when only the project is named: "خدت دفعة من عميل شقة كذا", "العميل دفع"
- [x] Engineer-editable category words at `/transactions/keywords/`
- [x] Migration `finance.0003_quick_entry` only adds columns and tables; existing records were compared with the backup and are unchanged
- [x] A notice waiting for one user is dropped at sign-in and sign-out, so it cannot appear to the next user of the same browser

### 2026-12-26: Piasters on every screen (branch `feature/finance-phase-1`)

- [x] One rule for all amounts in `projects/formatting.py` and `app.js`: 4,250.50 in full, 4,250 without .00
- [x] Fixed: the installment edit box dropped piasters when saved
- [x] Fixed: the entry dialog showed NaN for the balance and an empty list of stages

### 2026-12-26: Activity history (branch `feature/finance-phase-1`)

- [x] Every create, edit and delete of a payment or expense is logged with user, time, old value and new value, in the same database transaction as the change
- [x] Read-only page at `/transactions/activity/` for engineers, filtered by project, user and date
- [x] Entries cannot be changed or deleted through the app's models; they stay readable after a user or project is removed
- [x] Removing a project stage is logged on the expenses it was linked to
- [x] Migration `finance.0002_activity_log` only adds a table; existing records were compared with the backup and are unchanged
- [x] 18 new tests, 62 in total

### 2026-12-26: Full-stack platform (branch `feature/full-stack-app`)

- [x] Django app with engineer and client roles, username and password login, show or hide password, "remember me" and logout
- [x] Projects: create, edit, status, progress, stages with budgets, payment schedule, images, search and filters, details page with three tabs
- [x] Client account created from the project form, with a unique username suggested from the name and a random password shown once; client list, details, edit, deactivate, password reset
- [x] Payments and expenses with methods, types, categories, receipts and stage links; transactions page with filters and details
- [x] Calculations for projects, clients and the company, including the opening balance; a schedule status (paid, next, late) derived from payments
- [x] Client portal: My project (before and after slider, room tour, stages, account summary) and My payments, without any expense or profit data
- [x] Permission-checked file serving for all uploads
- [x] Approved design reproduced from `design/3DECOR platform design.html`: brand fonts self-hosted, Arabic RTL, EGP formatting, desktop and mobile layouts
- [x] Demo data command matching the design figures (engineer, 6 clients, 6 projects)
- [x] 44 automated tests passing; production build checked (`collectstatic`, `check --deploy`, Waitress)
- [x] README rewritten with setup, demo accounts, calculations and production steps

### 2026-12-25: Project base

- [x] Connected to the existing repository and inspected it: three logos and one brand file, no code
- [x] Kept all original files unchanged
- [x] Added `README.md`, `DEVELOPMENT_LOG.md`, `CLAUDE.md` and `.gitignore`

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-26 | Receipts are read on the phone with Tesseract, not by an AI or OCR service | Zero running cost, and photos stay private; the price is weak handwriting reading |
| 2026-12-26 | The company percentage is worked out from expenses, shown on the project page, never stored and never subtracted from the company cash balance | Totals always come from records |
| 2026-12-26 | Quick entry fills in today, cash and "installment" when the text does not mention a date, payment method or payment type. An unclear one ("last week", "visa") still stays empty | Owner's choice, replacing the earlier rule of leaving both empty; nothing is saved before review |
| 2026-12-26 | The parser is chosen by `QUICK_ENTRY_PARSER` behind the interface in `finance/parsing/base.py` | Another provider can be added without changing the pages |
| 2026-12-26 | Payments and expenses are written only through `finance/activity.py` | One path guarantees that every change is logged, including later features such as quick entry |
| 2026-12-26 | An edited payment keeps its receipt number and is marked "معدّل" with the edit date; the engineer can still open the older version | Owner's decision |
| 2026-12-26 | Receipt numbers are continuous; demo data takes none, so the first real payment in production is receipt 1 | Owner's decision |
| 2026-12-26 | No merge into `main` and no deployment without the owner's approval | Owner's decision |
| 2026-12-26 | Not hosted on Cloudflare Workers | The free plan allows 10 ms of CPU per request and engineer pages need 30-40 ms; its Django database backends have no transactions, and Django's PostgreSQL backend is not supported there |
| 2026-12-26 | If Google Cloud is chosen: minimum 0 instances, the lowest possible maximum, a 1 USD budget alert and written steps to stop the service | Owner's decision |
| 2026-12-26 | Django + SQLite, server-rendered pages, no JavaScript build | Small team, one server, simple to back up; runs without Node.js |
| 2026-12-26 | Arabic RTL only for the first version, Western digits for money | Matches the approved design; numbers stay easy to read and copy |
| 2026-12-26 | Totals are calculated from transactions, never stored | Figures cannot drift out of step with the records |
| 2026-12-26 | A client's initial or reset password is shown once and never stored in readable form | Safety; the engineer can always reset it |
| 2026-12-26 | Uploaded files are served only after a permission check | Clients must not reach other clients' images or internal receipts |
| 2026-12-26 | Demo records are flagged and the seed command only touches them | Development data stays separate from real company records |
| 2026-12-26 | The design's role switch was replaced by real role-based login | Each person sees only what their account allows |
| 2026-12-26 | Default stage budgets total 80% of the contract value | Same split as the approved design; editable per project |
| 2026-12-25 | Work on branches; `main` changes only by an approved merge | Protects the project from accidental changes |
| 2026-12-25 | GitHub is the only source of truth | Development is run from a phone, with no local computer |
| 2026-12-25 | Secrets are excluded through `.gitignore` | Credentials must never reach GitHub |
