# Running and verifying the entry

## Local setup

Python 3.12 or 3.13 and a PostgreSQL server are sufficient. Docker is optional for local development.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:LLM_API_KEY = '<Workers AI API token>'
$env:CLOUDFLARE_ACCOUNT_ID = '<Cloudflare Account ID>'
$env:LLM_MODEL = '@cf/zai-org/glm-4.7-flash'
```

The default is Cloudflare Workers AI's [GLM-4.7-Flash](https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/), an inexpensive multilingual model available on the free plan. Follow the [Workers AI REST API setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) to create a token with Workers AI Read and Edit permissions and copy your Account ID. The [free allocation](https://developers.cloudflare.com/workers-ai/platform/pricing/) is 10,000 Neurons per day. Actual consumption depends on input/output tokens, so monitor usage during the practice replay. Simple questions can be answered directly by a SQL statement to reduce inference calls. Other OpenAI-compatible endpoints can be configured without changing the query logic.

Cloudflare [documents zero retention for standard stateless inference and no training on inputs](https://developers.cloudflare.com/workers-ai/platform/data-usage/). The application only sends relevant bounded query results for inference when necessary and keeps no database rows or model answers across requests. Use an in-environment compatible model endpoint if the competition interprets its rules to prohibit transient third-party inference. Local development can read `.env` (create it from `.env.example` and fill the token and Account ID). Never commit that file.

An alternative is Groq with `LLM_BASE_URL=https://api.groq.com/openai/v1` and `LLM_MODEL=openai/gpt-oss-120b`. Enable [zero data retention](https://console.groq.com/docs/your-data) in its data controls and verify actual account quotas before use. Cerebras (`https://api.cerebras.ai/v1`, `qwen-3.8-27b`) offers a $5 trial after payment-method verification. Google's [unpaid Gemini terms](https://ai.google.dev/gemini-api/terms) allow submitted data to be used for model improvement, so avoid its unpaid tier for scoring database content.

Start an isolated local Postgres practice database:

```powershell
docker run --name ekam-practice-postgres -e POSTGRES_PASSWORD=practice-local-only -e POSTGRES_DB=practice -p 127.0.0.1:55433:5432 -d postgres:16-alpine
$env:PRACTICE_DB_URL = 'postgresql://postgres:practice-local-only@127.0.0.1:55433/practice'
$pack = '<path to extracted competition pack>'
python scripts/load_practice.py --schema "$pack/practice_schema.sql" --workbook "$pack/grihasta_practice_data.xlsx"
```

Load only into a fresh practice database. To give the API a read-only practice login:

```powershell
docker exec ekam-practice-postgres psql -U postgres -d practice -c "CREATE ROLE practice_reader LOGIN PASSWORD 'practice-reader-local'; GRANT USAGE ON SCHEMA public TO practice_reader; GRANT SELECT ON ALL TABLES IN SCHEMA public TO practice_reader;"
$env:PRACTICE_DB_URL = 'postgresql://practice_reader:practice-reader-local@127.0.0.1:55433/practice'
```

Start the API:

```powershell
python -m app --host 127.0.0.1 --port 8000
```

In another PowerShell terminal, set the same practice URL and pack variables:

```powershell
$source = Invoke-RestMethod http://127.0.0.1:8000/connect -Method Post -ContentType application/json -Body (@{db_url=$env:PRACTICE_DB_URL} | ConvertTo-Json)
Invoke-RestMethod http://127.0.0.1:8000/chat -Method Post -ContentType application/json -Body (@{source_id=$source.source_id;session_id='demo';message='What time does your Koramangala store open?'} | ConvertTo-Json)
python scripts/evaluate.py --examples "$pack/practice_examples.json"
```

The evaluation script tests the API contract, elapsed time, handoff flags and displays actual versus expected answers for manual factual review. It maintains turn order within each session. On a single local service it also reports inference call and token counts, which can be extrapolated to estimate judging usage. Provider dashboards are authoritative for billing and quotas.

## Tests

```powershell
python -m pytest -q
$env:TEST_DB_URL = 'postgresql://practice_reader:practice-reader-local@127.0.0.1:55433/practice'
python -m pytest -q
```

The second command includes real Postgres integration tests when the database is available. For the separate-schema check, create an independent database in your practice container:

```powershell
docker exec ekam-practice-postgres createdb -U postgres venue_test
docker exec ekam-practice-postgres psql -U postgres -d venue_test -c "CREATE SCHEMA venue; CREATE TABLE venue.spaces (id int PRIMARY KEY, label text, capacity int); INSERT INTO venue.spaces VALUES (1, 'Atlas', 42); GRANT USAGE ON SCHEMA venue TO practice_reader; GRANT SELECT ON ALL TABLES IN SCHEMA venue TO practice_reader;"
$env:TEST_UNSEEN_DB_URL = 'postgresql://practice_reader:practice-reader-local@127.0.0.1:55433/venue_test'
python -m pytest -q
```

These tests use a deterministic stub model to validate the infrastructure without spending model credits. The 30-example replay with a configured real model is necessary to measure answer quality and latency.

## Vercel deployment

Vercel's [FastAPI support](https://vercel.com/docs/frameworks/backend/fastapi) detects `app/main.py`. The included `vercel.json` sets a 60-second platform timeout. The application uses its own tighter scoring deadlines.

1. Create an [Upstash Redis](https://upstash.com/) database on the free tier and copy its REST URL and token. Choose a region near the Vercel function if possible.
2. Generate a separate application encryption key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
3. Import the GitHub repository into Vercel and select the FastAPI framework preset. Set production environment variables `LLM_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, `LLM_MODEL`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` and `STATE_ENCRYPTION_KEY` in the project settings. Leave `LLM_BASE_URL` unset for Cloudflare. Configure the deployment to be publicly accessible without Vercel authentication.
4. Deploy the frozen commit and use the production HTTPS domain as the base URL. Verify `/health` and evaluate the practice API using a publicly reachable Postgres instance with a read-only login. Use a free hosted Postgres service or a cloud instance you control for the practice database.

Redis keeps encrypted database connection settings and schema metadata plus encrypted user messages for up to 72 hours. It stores neither retrieved rows nor generated answers. The short-lived session lock coordinates turns across separate Vercel instances. The deployment requires a publicly reachable Postgres host and rejects private network destinations.

## Docker deployment alternative

Build the application image and run it on one persistent instance that permits outbound TCP connections to the supplied Postgres hosts:

```sh
docker build -t ekam-support .
docker run -d --restart unless-stopped --name ekam-support --env-file .env -p 127.0.0.1:8000:8000 ekam-support
```

Set your model configuration in the private `.env` file. Terminate HTTPS at a hosting platform's reverse proxy or your domain's HTTPS proxy and forward requests to port 8000. With in-memory state, use a single application process and instance. Configure no application authentication, no extra path prefix, and a proxy request timeout of at least 60 seconds. Disable request-body logging and ensure the model service has sufficient concurrency and quota for the judging period.

Verify `/health`, then run the evaluation script against the public base URL. The public host must be able to reach the practice database for that replay, so host practice Postgres separately or use a reachable test database. Never expose database credentials in the video, repository or logs.

Submission includes the public repository URL, its HTTPS API base URL, and a 2–3-minute recording showing `/connect`, a lookup, a multi-turn query, and a genuine handoff. Keep the submitted service online for the entire scoring window and deploy the frozen commit.
