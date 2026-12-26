# Development Log

Newest milestone first.

## Pending

- [ ] Review the branch `feature/full-stack-app` and merge it into `main` through a pull request
- [ ] Choose hosting, set up HTTPS and the production `.env`, then create the real engineer account
- [ ] Place room-tour hotspots on each real project's images; projects without their own 3D model show the demo model
- [ ] Decide whether to add password recovery by email or SMS (today the engineer resets client passwords)
- [ ] Decide on automatic backups of `db.sqlite3` and `media/`
- [ ] Optional: export transactions to Excel or PDF; English interface

## Completed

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
