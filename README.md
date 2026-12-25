# 3Decor Dashboard

A SaaS dashboard for interior design and finishing companies.

**Status:** project base ready. No application code yet.
See [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) for completed work, pending work and decisions.

## Setup

There is nothing to install or run yet. Setup steps will be added here with the first application code.

## What is in the repository

| File | Purpose |
|---|---|
| `logo 1.PNG` | Full logo: symbol above the wordmark |
| `logo 2.PNG` | Symbol only |
| `logo 3.PNG` | Horizontal wordmark |
| `colors and font.txt` | Original brand colors and fonts |
| `README.md` | Overview, setup and progress |
| `DEVELOPMENT_LOG.md` | Completed tasks, pending tasks, decisions |
| `CLAUDE.md` | Project rules Claude reads at the start of each session |
| `.gitignore` | Keeps secrets and generated files out of Git |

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

Never commit passwords, API keys or tokens. Real values belong in the hosting provider's settings or in a local `.env` file, which Git ignores.
