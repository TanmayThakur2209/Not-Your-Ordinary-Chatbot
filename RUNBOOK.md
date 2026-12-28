# Runbook

## Local practice database

The supplied workbook has one sheet per table. Start Docker Desktop, then create a fresh PostgreSQL database and load the workbook:

```powershell
docker run --name nyoc-practice-postgres -e POSTGRES_PASSWORD=practice-local-only -e POSTGRES_DB=practice -p 127.0.0.1:55433:5432 -d postgres:16-alpine
$env:PRACTICE_DB_URL = 'postgresql://postgres:practice-local-only@127.0.0.1:55433/practice'
$pack = '<path to extracted competition pack>'
python scripts/load_practice.py --schema "$pack/practice_schema.sql" --workbook "$pack/grihasta_practice_data.xlsx"
```

Create a read-only user for the app:

```powershell
docker exec nyoc-practice-postgres psql -U postgres -d practice -c "CREATE ROLE practice_reader LOGIN PASSWORD 'practice-reader-local'; GRANT USAGE ON SCHEMA public TO practice_reader; GRANT SELECT ON ALL TABLES IN SCHEMA public TO practice_reader;"
```

Run `npm ci` and `npm run build` to build the React frontend. Run `python -m app`, open `http://127.0.0.1:8000`, and connect with `postgresql://practice_reader:practice-reader-local@127.0.0.1:55433/practice`. To restart an existing practice container, run `docker start nyoc-practice-postgres`.

## Verify

```powershell
python -m pytest -q
$env:TEST_DB_URL = 'postgresql://practice_reader:practice-reader-local@127.0.0.1:55433/practice'
python -m pytest -q
$env:PRACTICE_DB_URL = $env:TEST_DB_URL
python scripts/evaluate.py --examples "$pack/practice_examples.json"
```

The evaluation script replays the example conversations and prints expected and actual answers. Review the answers for factual accuracy as well as handoff decisions.

## Vercel

The FastAPI app is deployed through `vercel.json`. Configure these production environment variables in Vercel:

- `LLM_API_KEY` and `CLOUDFLARE_ACCOUNT_ID` for Cloudflare Workers AI.
- `LLM_MODEL` for the selected model.
- `STATE_ENCRYPTION_KEY` for encrypting stored state. Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
- `KV_REST_API_URL` and `KV_REST_API_TOKEN`, provided by the linked Upstash integration. The equivalent `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` names are also supported.

Keep credentials in environment variables or `.env`, outside Git. The public `/connect` endpoint requires a PostgreSQL database reachable from Vercel. Local `127.0.0.1` database URLs only work with a locally running app.
