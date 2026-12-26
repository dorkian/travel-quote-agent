# Runbook

| Symptom | What the system does | What to do |
|---|---|---|
| Model server down | Tries 3 times, then hands the email to an agent | Start Ollama, run `graph` again for those emails |
| Search unavailable | Same: hand-off to an agent | Check Ollama and the database |
| Database down | The command fails with a connection error | `docker compose up -d --wait db` |
| Supplier API does not answer | The offer is marked `unknown` in the draft | An agent asks the supplier |
| Release gate says `BLOCKED` | `eval` exits with code 1 | Do not ship. Read the listed cases |
| Prices changed | Drafts read prices from the database | Edit `data/price_list.csv`, then `uv run python -m tqa ingest` |

Note: `ingest` adds and updates offers. It does not remove offers that were deleted from the file.

## Where to look

Each `eval` and `graph` run writes one row to the `runs` table: outcome, model, tokens and latency. No email text, unless `TQA_TRACE_CONTENT=1` (test accounts only).

```bash
docker compose exec db psql -U tqa -d tqa -c \
  "select case_id, status, latency_ms from runs order by id desc limit 10"
```

The run checkpoints **do** contain the email text. There is no retention rule yet.

## Adding a failure to the tests

Put the email in `data/emails/`, its expected result in `data/golden.json`, and run `eval`. Once it passes, add its name to `data/baseline.json`.
