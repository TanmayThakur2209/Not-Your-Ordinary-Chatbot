import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.assistant import HANDOFF, answer_question
from app.database import connection_options, open_connection
from app.model import ChatModel, ModelError
from app.schema import discover
from app.state import Source, State, StateError


class ConnectRequest(BaseModel):
    db_url: str = Field(min_length=1, max_length=8192)


class ConnectResponse(BaseModel):
    source_id: str


class ChatRequest(BaseModel):
    source_id: str = Field(min_length=1, max_length=128)
    session_id: str = Field(min_length=1, max_length=256)
    message: str = Field(min_length=1, max_length=6000)


class ChatResponse(BaseModel):
    answer: str = Field(max_length=1000)
    handoff: bool


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=4), trust_env=False) as client:
        app.state.store = State(client)
        app.state.model = ChatModel(client)
        yield


app = FastAPI(title='Ekam Customer Support API', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount('/assets', StaticFiles(directory=Path(__file__).resolve().parent.parent / 'public' / 'assets', check_dir=False), name='assets')


@app.get('/', include_in_schema=False)
async def frontend():
    return FileResponse(Path(__file__).resolve().parent.parent / 'public' / 'index.html')


@app.get('/health')
async def health():
    if not app.state.model.configured:
        return JSONResponse({'status': 'model_configuration_missing'}, status_code=503)
    try:
        if app.state.store.redis_url:
            await app.state.store.redis('PING')
    except StateError:
        return JSONResponse({'status': 'state_unavailable'}, status_code=503)
    return {'status': 'ok', 'model_usage': app.state.model.usage}


@app.post('/connect', response_model=ConnectResponse)
async def connect(request: ConnectRequest):
    try:
        options = connection_options(request.db_url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    try:
        async with asyncio.timeout(52):
            async with await open_connection(options) as connection:
                schema = await discover(connection)
            source_id = uuid4().hex
            await app.state.store.save_source(source_id, Source(options, schema))
    except (psycopg.Error, StateError, OSError, TimeoutError):
        raise HTTPException(503, 'Could not connect to or discover the supplied database.') from None
    return {'source_id': source_id}


@app.post('/chat', response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        async with asyncio.timeout(27):
            store = app.state.store
            source = await store.get_source(request.source_id)
            if source is None or not source.schema.tables:
                return HANDOFF.copy()
            key = store.session_key(request.source_id, request.session_id)
            async with store.session_lock(key):
                history = await store.get_history(key)
                try:
                    # Reserve time for durable state and the HTTP response.
                    async with asyncio.timeout(23):
                        result = await answer_question(app.state.model, source.options, source.schema, history, request.message)
                except (TimeoutError, ModelError, psycopg.Error, OSError):
                    result = HANDOFF.copy()
                finally:
                    await store.save_history(key, [*history, request.message])
                return result
    except (TimeoutError, StateError, ModelError, psycopg.Error, OSError):
        return HANDOFF.copy()
