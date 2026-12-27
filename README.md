# Ekam database assistant

A customer-support chat interface and API for questions about an unfamiliar PostgreSQL database.

## How it works

1. `/connect` inspects the accessible tables, columns and keys, then returns a source ID.
2. `/chat` sends the schema and conversation context to Cloudflare Workers AI. The model requests SQL queries or a human handoff.
3. The SQL guard parses each query and restricts it to permitted read-only operations. PostgreSQL executes it in a read-only transaction with time and result limits.
4. The model answers using the query results. Redis stores encrypted connection details and conversation messages so Vercel instances can share sessions.

The model can make mistakes. The practice benchmark identified incorrect answers, so review accuracy before relying on the service.

## Run locally

Install Python 3.12 or 3.13, then run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Set `LLM_API_KEY` and `CLOUDFLARE_ACCOUNT_ID` in `.env`. Install Node.js, run `npm ci` and `npm run build`, then run `python -m app` and open [http://127.0.0.1:8000](http://127.0.0.1:8000). For React development, run `npm run dev` in a second terminal while the API runs on port 8000.

## Code guide

- `frontend/` contains the React interface. Vite builds it into `public/`.
- `app/main.py` defines the API endpoints and request deadlines.
- `app/schema.py` and `app/database.py` inspect and query PostgreSQL.
- `app/sql_guard.py` checks model-generated SQL.
- `app/assistant.py` and `app/model.py` handle the model conversation.
- `app/state.py` stores sources and sessions.
- `scripts/` loads and evaluates the supplied practice data.

See [RUNBOOK.md](RUNBOOK.md) for practice data, tests and Vercel configuration.
