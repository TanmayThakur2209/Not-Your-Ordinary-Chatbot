# Schema-aware Customer Support API

Ekam AI Build Sprint entry. The API answers customer questions from a newly connected PostgreSQL database and hands off when reliable evidence is unavailable or a human must intervene.

## Approach

`POST /connect` discovers accessible tables, column types, primary keys, foreign keys and unique constraints using PostgreSQL's catalog. An opaque source ID identifies the connection and metadata. No database rows are cached.

`POST /chat` gives an OpenAI-compatible model the discovered schema and relevant customer messages. It requests targeted SQL, parsed using PostgreSQL's grammar, validated against the discovered schema and executed inside a read-only transaction. Simple queries can directly produce a grounded answer, saving a model call. For complex questions, the model sees bounded results and can refine the query or compose a grounded response.

The guard rejects writes, multi-statement requests, unsupported functions, unrecognised relations, wildcards and identified private columns. Statement, row, response and request limits bound resource use. Conversations are isolated by source and session ID. Independent sessions run asynchronously. Prior user messages support follow-ups. Vercel deployments use encrypted Redis state with automatic expiry; local deployments use memory.

## Run

Install dependencies and configure `LLM_API_KEY` and `CLOUDFLARE_ACCOUNT_ID` for the default Cloudflare model. Then run:

```sh
pip install -r requirements-dev.txt
python -m app --host 0.0.0.0 --port 8000
```

Both required endpoints accept JSON and return the competition's exact success response fields. See [RUNBOOK.md](RUNBOOK.md) for loading practice data, testing, running with Docker, and hosting over HTTPS.

## Modules

- `main.py` — API contract, source/session state and deadlines.
- `schema.py`, `database.py` — Postgres introspection and bounded execution.
- `sql_guard.py` — PostgreSQL AST validation.
- `assistant.py`, `model.py` — query/answer loop and model transport.
- `state.py` — session and source state.
