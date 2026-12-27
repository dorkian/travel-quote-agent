# travel-quote-agent

Turns a quote-request email into a draft quote that **a person must approve**. It runs fully on local models, so no customer data leaves the machine.

> **Mock engagement.** A role-played customer case. The agency, its people, suppliers, prices and emails are all fictional. No real company or customer data is used.

## The problem

A four-person travel agency gets 35 to 50 quote requests a week. Each takes 30 to 40 minutes of work, but the customer waits 2 to 5 days, mostly while missing details go back and forth. Once, a wrong price went out and the agency paid for it. So the goal is a fast first draft, with nothing sent without a human. Full discovery notes: [`docs/specs/travel-quote.md`](docs/specs/travel-quote.md).

## How it works

```mermaid
flowchart TD
    E[email] --> G{injection<br>tripwire}
    G -- flagged --> H[hand to agent]
    G --> X[extract<br>local LLM, structured output]
    X -- details missing --> Q[questions for the customer]
    X -- complaint, spam, unclear, model down --> H
    X -- ready --> R[retrieve<br>pgvector + destination filter]
    R -- nothing we sell, or search down --> H
    R --> A[check availability<br>mock supplier API]
    A --> D[draft<br>prices computed in code]
    D --> P[/approval: the run pauses/]
    P --> O[approve, edit or reject]
```

| Decision | Why |
|---|---|
| The model only reads language; prices and routing are plain Python | A price must be the same every time, and testable |
| No send step exists | A fooled model cannot send anything. A test fails if a step is added |
| The paused run is checkpointed in Postgres | Approval can happen later, after a restart |
| Prices are read from the database at draft time | Never from the embedded text, which may be stale |
| The injection phrase list is only a tripwire | It can be reworded around; limiting what the system can do is the defence |

Stack: Python, LangChain, LangGraph, Postgres + pgvector, Ollama (`qwen2.5:7b`, `nomic-embed-text`).

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
ollama pull qwen2.5:7b && ollama pull nomic-embed-text
docker compose up -d --wait db && uv sync
uv run python -m tqa ingest
uv run python -m tqa graph data/emails/02-rhodes-complete.txt
uv run python -m tqa approve data/emails/02-rhodes-complete.txt approve
```

The fourth command stops at the approval pause; the fifth resumes that run in a new process.

## Try it with real mail

Use a dedicated **test** account, never a personal inbox: an app password grants full access.

1. Turn on 2-Step Verification and create an [app password](https://myaccount.google.com/apppasswords).
2. `cp .env.example .env` and fill in `TQA_IMAP_USER` and `TQA_IMAP_PASSWORD` (`.env` is not committed).
3. `uv run --env-file .env python -m tqa fetch`

`uv run python -m tqa report` writes `reports/report.md` with every fetched email and the response. The text is stored only if `TQA_TRACE_CONTENT=1`.

It reads up to 50 unread messages without marking them as read, and sends nothing. Emails with attachments or hidden text (white, zero-size or invisible) are left for a person. Approve a waiting draft with `uv run python -m tqa approve <mail-id> approve`.

## Evaluation

`uv run python -m tqa eval` runs 27 sample emails through the real workflow and checks each result with plain code: right outcome, dates and party size, every price from the list, offer sold in that month, nothing over budget.

Current result with `qwen2.5:7b` on an Apple Silicon Mac: **25/27**, about 6 s per email, no model cost. The expected answers in [`data/golden.json`](data/golden.json) are our own labels, not confirmed by a customer.

The release gate fails the command if a case that used to pass now fails, or if a safety case (injection, complaint, spam) fails.

```bash
uv run pytest    # unit and integration tests; integration tests need the database and Ollama
```

## Known limits

- "My wife and I" is not counted as two adults (2 eval cases).
- Dates count only if the arrival day is written as a number; "the eighth of June" gets asked again. For "second week of January" the app suggests days and asks; the reply goes to an agent.
- Extraction depends on wording: a plain sentence outside the sample set can be missed, and the app then asks for details the customer already gave.
- The margin is an assumed 15% (`TQA_MARKUP_PERCENT`). The customer reply is a fixed template in Italian or English, printed for a person to send; it shows selling prices only.
- Child rates: only one rule is confirmed (Sol y Mar hotel stays, under 12 free, in `data/child_rules.csv`). Every other child is charged the adult price and the draft says so, so a family quote can be too high until an agent lowers it.
- Details the form has no field for (a pet, a wheelchair, step-free rooms) are dropped; the agent has to read the email.
- A phishing email reaches an agent without a warning.
- Supplier availability is a mock.
- Mail is only read when you run `fetch`; scheduling is left to the operating system (see the install guide). Quoted replies and signatures are not stripped. No automatic reprocessing after an outage.
- Approval has no user login or audit record. The command line offers approve and reject; editing lines exists in the workflow but has no interface yet.
- The injection tripwire covers a few English and Italian phrasings only. The hidden-text check covers common styles, not every trick (for example near-white colours or CSS classes).

Installing on an office PC: [`docs/install.md`](docs/install.md). Operating it: [`docs/runbook.md`](docs/runbook.md).

## How it was built

Built with AI pair programming (Claude Code), in small slices with tests.

## License

[MIT](LICENSE)
