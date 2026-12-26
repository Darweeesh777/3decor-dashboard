# 3Decor Dashboard

A web platform for 3DECOR interior design and finishing: an Arabic (RTL) workspace for the engineer and a private portal for each client.

**Status:** first full version built on branch `feature/full-stack-app`; financial features (phase 1) in progress on `feature/finance-phase-1`. See [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) for what is done, what is pending and why decisions were made.

## What it does

**Engineer** (signs in to the full workspace)

- Dashboard: company cash balance, money collected and spent, project statuses, a strip of projects with the 3D model split at each project's progress, collections and spending over the last 6 months, payments due, and the latest transactions.
- Projects: add, edit, search and filter by status. Each project has stages with budgets, a payment schedule, images, and three tabs: Overview, Financial transactions and Project images.
- Creating a project can create the client's account in the same step. The username is suggested from the client's name, for example `ahmeddarwesh`, and is made unique automatically (`ahmeddarwesh2`). A random password is shown **once** after saving.
- Clients: list, details, edit, deactivate and reset password (the new password is again shown once).
- Stage status: the engineer marks each stage as not started, under way or finished; dates are recorded and can be corrected. Spending and overall progress never change it.
- Apartment rooms: on the project's "غرف الشقة" page the engineer adds rooms, places them on the model and uploads photos for each, with a type, a cover and an order. The client presses a room to see its shared photos.
- Payments: cash, bank transfer, cheque or other; types deposit, installment, progress payment, final payment or other; optional receipt (image or PDF).
- Expenses: an item (بند) such as plumbing or painting, a type (materials, labor, transport, equipment or other) and a description with tap-to-fill suggestions, optionally linked to a project stage.
- Transactions page with filters (project, payment or expense, category, date range, text) and a details page for each transaction.
- Quick entry: type or dictate one sentence, for example `صرفت 3500 جنيه أسمنت ورمل لشقة التجمع و1200 للسباك`, review the draft cards, then confirm. A date or payment method that is not mentioned becomes today and cash, and a payment with no type becomes an installment. Local rules, no AI service. The words that decide the category can be edited.
- Items page: add, rename or delete items, suggested descriptions and quick entry words. The project page shows spending per item.
- Company fee per project: a percentage worked out from the project's expenses, or a fixed amount that is recorded as ordinary expenses.
- Receipt photos: take a photo while recording an expense, on each quick entry card, or later from the expense page or the "من غير إيصال" list. The phone makes the photo smaller before upload. Photos are private: a client cannot open an expense receipt.
- Receipt reading: at `/transactions/receipt/` the engineer takes a photo and the browser reads it by itself with a self-hosted copy of Tesseract (`static/vendor/tesseract`, about 6 MB, loaded on first use). It fills the amount, date, method, description, item and type for review. No outside service or fee. Printed receipts work best; unreadable handwriting is left empty.
- Repeat warning: an expense with the same project, amount and date as a saved one is shown before saving; the engineer can still save it.
- Activity history: a read-only page showing who added, edited or deleted a payment or expense, when, and the old and new values. Filter by project, user or date.
- Opening balance for the company cash figure.

**Client** (signs in to their own project only)

- My project: progress, a before and after slider, the room tour, stages completed and remaining, the contract value, the amount paid and the next payment.
- My payments: what was paid, the payment schedule, and the remaining balance.
- Clients see a project's spending (item, text, date, amount) only when the engineer switches it on for that project. They never see notes, expense receipts, profit, the company percentage or other clients. Their uploaded files are also protected: every file goes through a permission check.

## How the numbers are calculated

Totals are never typed in or stored. They are calculated from the recorded payments and expenses every time a page opens, so they cannot go out of step.

| Figure | Formula |
|---|---|
| Collected (project) | sum of the project's payments |
| Spent (project) | sum of the project's expenses |
| Remaining on the client | contract value − collected, never below 0; not shown when the project has no contract value |
| Net cash movement (project) | collected − spent |
| Company percentage (project) | sum of the project's expenses × percentage; shown only, not taken from the company cash balance |
| Company cash balance | opening balance + all payments − all expenses |

Example: contract 500,000, paid 200,000, spent 120,000 → remaining 300,000 and net 80,000.

A scheduled payment counts as paid once the client's total payments cover it and every payment before it. The next unpaid one is "next"; it becomes "late" after its due date.

The contract value is optional. Without it a project has no remaining figure, no automatic payment schedule and no stage budgets; installments and budgets can still be added by hand.

New projects get eight default stages (مباني، محارة، تأسيس، عزل، أرضيات، دهانات، نجارة، تسليم). Their budgets add up to 80% of the contract value and can be edited. If you tick "create schedule", five payments of 25/25/20/20/10% are spread between the start and delivery dates.

## Setup (Windows)

You need **Python 3.10 or newer** (tested with 3.13) and **Git**.

```bash
git clone https://github.com/Darweeesh777/3decor-dashboard.git
cd 3decor-dashboard
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed_demo
.venv\Scripts\python manage.py runserver
```

Open http://127.0.0.1:8000.

On macOS or Linux use `.venv/bin/` instead of `.venv\Scripts\` and `cp` instead of `copy`.

### Demo accounts (development only)

`seed_demo` adds six sample projects, matching the approved design, with their payments, expenses and images.

| Role | Username | Password |
|---|---|---|
| Engineer | `engineer` | `3decor-demo` |
| Client | `karim.mansour`, `hala.elsayed`, `mahmoud.fathy`, `nourhan.adel`, `sherif.wahba`, `rania.gamal` | `3decor-demo` |

All demo records are marked as demo. `seed_demo --reset` deletes and recreates **only** demo records, never real ones. The command refuses to run when `DJANGO_DEBUG=0` unless you add `--force`. Set `DEMO_PASSWORD` in `.env` to use a different demo password.

### Real use

To create the real engineer account:

```bash
.venv\Scripts\python manage.py shell -c "from accounts.models import User; u=User(username='NAME', full_name='م. الاسم', role='engineer'); u.set_password('A-STRONG-PASSWORD'); u.save()"
```

Client accounts are then created from the add-project page.

## Tests

```bash
.venv\Scripts\python manage.py test
```

151 tests cover:

- sign-in and sign-out, and redirects by role
- creating a project with an automatic client account, unique usernames and the one-time password
- editing projects and progress, search and filters, images and the payment schedule
- payment and expense calculations, including the example above
- transaction filters and validation
- the quick-entry parser (44 Egyptian Arabic sentences), draft confirmation and saving only once
- money display with and without piasters
- the activity history: recording, filters, permissions and protection from changes
- the client seeing only their own project, and spending only where it is switched on
- protected files and password reset

## Production build

```bash
set DJANGO_DEBUG=0
set DJANGO_SECRET_KEY=<a long random value>
set DJANGO_ALLOWED_HOSTS=your-domain.com
set DJANGO_HTTPS=1
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py collectstatic --noinput
.venv\Scripts\python manage.py check --deploy
.venv\Scripts\waitress-serve --listen=0.0.0.0:8000 config.wsgi:application
```

- Static files are served by WhiteNoise with hashed, compressed file names.
- Uploaded files live in `media/` and are served only through the permission-checked `/files/` address. Back up `media/` and `db.sqlite3` together.
- `DJANGO_HTTPS=1` turns on the HTTPS redirect and HSTS; use it only behind HTTPS.
- To try the production build locally over plain HTTP, set `DJANGO_SECURE_COOKIES=0`, otherwise the browser will not keep the login cookie.

## Project structure

| Path | Purpose |
|---|---|
| `config/` | Settings, main URLs, WSGI entry point |
| `accounts/` | User model with engineer and client roles, sign-in, client accounts, username and password generation |
| `projects/` | Projects, stages, payment schedule, images, dashboard, protected files, demo data command (`management/commands/seed_demo.py`), template filters for EGP and Arabic dates |
| `finance/` | Payments, expenses, company opening balance; `services.py` holds every calculation; `activity.py` is the only place that writes payments and expenses, and logs each change; `quick_entry.py` and `parsing/` turn text into drafts |
| `portal/` | Client pages: My project and My payments |
| `templates/` | Pages (Django templates, Arabic RTL) |
| `static/css/app.css`, `static/js/app.js` | The design system and page behavior (no build step) |
| `static/fonts/` | Brand fonts, self-hosted |
| `static/img/demo/` | Demo 3D model and room renders |
| `design/3DECOR platform design.html` | The approved design, kept as the visual reference |
| `logo 1.PNG`, `logo 2.PNG`, `logo 3.PNG`, `colors and font.txt` | Original brand files (unchanged) |
| `CLAUDE.md` | Project rules Claude reads at the start of each session |

**Stack:** Python, Django 5.2, SQLite, Pillow, WhiteNoise, Waitress. The front end is server-rendered HTML with plain CSS and JavaScript, so there is no Node.js build.

## Brand

| Color | HEX | Share |
|---|---|---|
| Deep Charcoal | `#17191B` | 55% |
| Graphite Grey | `#55585A` | 20% |
| Warm Stone | `#C9C5BC` | 15% |
| Electric Orange | `#FF5A1F` | 10% |

| Use | Font |
|---|---|
| Headlines | Bricolage Grotesque (SemiBold) |
| H2 and body | IBM Plex Sans (SemiBold, Regular) |
| Arabic | IBM Plex Sans Arabic (Bold, SemiBold, Regular) |

## Working from a phone

1. Open a Claude Code session on this repository and describe the change.
2. Claude works on a branch, then commits and pushes it to GitHub.
3. Review the branch in the GitHub app or website.
4. Merge into `main` when you are happy with it.

## Secrets

Never commit passwords, API keys or tokens. Real values belong in the hosting provider's settings or in a local `.env` file, which Git ignores. `db.sqlite3` and `media/` are also ignored, because they hold real client data.
