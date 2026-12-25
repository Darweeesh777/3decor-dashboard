# Development Log

Newest milestone first.

## Pending

- [ ] Confirm the feature list for the first version
- [ ] Confirm languages (Arabic, English or both)
- [ ] Choose the tech stack, database and hosting
- [ ] Create the application and add setup steps to the README

## Completed

### 2026-12-25: Project base

- [x] Connected to the existing repository and inspected it: three logos and one brand file, no code
- [x] Kept all original files unchanged
- [x] Added `README.md`, `DEVELOPMENT_LOG.md`, `CLAUDE.md` and `.gitignore`

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-25 | Work on branches; `main` changes only by an approved merge | Protects the project from accidental changes |
| 2026-12-25 | GitHub is the only source of truth | Development is run from a phone, with no local computer |
| 2026-12-25 | Secrets are excluded through `.gitignore` | Credentials must never reach GitHub |
