# Install on one office PC

For a trial. The app reads a mailbox, prepares drafts and sends nothing.

## Before you start

- A PC with 16 GB of RAM or more (recommended). Without a suitable graphics card each email is slower.
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (check its licence terms for your company size), [Ollama](https://ollama.com) and [uv](https://docs.astral.sh/uv/).
- A **separate trial mailbox** with 2-Step Verification and an [app password](https://myaccount.google.com/apppasswords). Forward quote requests to it. Never use a personal or main inbox: an app password grants full access.
- Turn on "start at login" in Docker Desktop and Ollama.

## Set up (once)

| Windows | macOS / Linux |
|---|---|
| `scripts\setup.bat` | `scripts/setup.sh` |

Then fill in `TQA_IMAP_USER` and `TQA_IMAP_PASSWORD` in `.env`.

## Daily use

| Windows | macOS / Linux |
|---|---|
| `scripts\start.bat` | `scripts/start.sh` |

It processes unread mail once and writes `reports/report.md`. The log is `logs/fetch.log`.
Approve a waiting draft with `uv run python -m tqa approve <mail-id> approve` (or `reject`).

`TQA_TRACE_CONTENT=1` in `.env` stores each email and response on this PC so the report can show them. Agree this with the mailbox owner first.

## Run it every 10 minutes

Windows (use the full path of your folder):

```bat
schtasks /create /tn tqa-fetch /sc minute /mo 10 /tr "C:\tqa\scripts\start.bat"
```

macOS / Linux (`crontab -e`, one line):

```
*/10 * * * * /path/to/travel-quote-agent/scripts/start.sh >/dev/null 2>&1
```

The PC must be on, awake and logged in. Remove the schedule with `schtasks /delete /tn tqa-fetch`, or delete the crontab line.

Problems: see the [runbook](runbook.md).
