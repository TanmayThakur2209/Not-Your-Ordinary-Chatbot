# Not Your Ordinary Chatbot Assistant

It answers natural-language questions about unfamiliar PostgreSQL databases. Connect a database and ask about its business data in a responsive chat interface. Answers are grounded in live query results; questions that cannot be answered safely are handed off.

## How it works

1. **Connect:** `POST /connect` validates the PostgreSQL URL and discovers accessible tables, columns, and keys.
2. **Understand:** `POST /chat` sends the discovered schema, conversation context, and question to an OpenAI-compatible model endpoint.
3. **Query safely:** The model proposes read-only SQL. A PostgreSQL parser checks it against discovered tables and approved operations. Queries run in read-only transactions with time and result limits.
4. **Answer with evidence:** The model uses returned rows to answer. If evidence is missing or uncertain, the API returns a human handoff.

## Architecture

- **Frontend:** React, Tailwind CSS, and Vite
- **API:** FastAPI endpoints in `app/main.py`
- **Database safety:** Schema discovery, `pglast` SQL validation, and Psycopg read-only queries
- **Model:** OpenAI-compatible chat completions, configured through environment variables
- **Session state:** In-memory locally; encrypted Upstash Redis across Vercel instances

## Run locally

Requires Python 3.15 and Node.js.

```powershell
git clone https://github.com/TanmayThakur2209/Not-Your-Ordinary-Chatbot.git
cd Not-Your-Ordinary-Chatbot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
npm ci
npm run build
python -m app
```

Set your model provider variables in `.env`, then open [http://127.0.0.1:8000](http://127.0.0.1:8000). For Vercel, configure model credentials, Upstash Redis credentials, and `STATE_ENCRYPTION_KEY`. Use a read-only database role; the database must be publicly reachable from Vercel.

Live app: [notyourordinarychatbot.vercel.app](https://notyourordinarychatbot.vercel.app). See [RUNBOOK.md](RUNBOOK.md) for practice-data setup and evaluation.
