import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
import httpx

from app.schema import Schema, Table


STATE_TTL = 72 * 60 * 60


class StateError(RuntimeError):
    pass


@dataclass
class Source:
    options: dict
    schema: Schema


class State:
    """In-process state locally, or encrypted Redis state across serverless instances."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.redis_url = (os.getenv('UPSTASH_REDIS_REST_URL') or os.getenv('KV_REST_API_URL', '')).rstrip('/')
        self.redis_token = os.getenv('UPSTASH_REDIS_REST_TOKEN') or os.getenv('KV_REST_API_TOKEN', '')
        encryption_key = os.getenv('STATE_ENCRYPTION_KEY', '')
        if any((self.redis_url, self.redis_token, encryption_key)) or os.getenv('VERCEL'):
            if not all((self.redis_url, self.redis_token, encryption_key)):
                raise StateError('Serverless deployments require Redis credentials and an encryption key.')
            self.cipher = Fernet(encryption_key.encode())
        self.sources: dict[str, Source] = {}
        self.histories: dict[str, list[str]] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    async def redis(self, *command):
        try:
            response = await self.client.post(
                self.redis_url, json=list(command),
                headers={'Authorization': f'Bearer {self.redis_token}'}, timeout=3,
            )
            response.raise_for_status()
            payload = response.json()
            if 'error' in payload:
                raise StateError('Redis command failed.')
            return payload['result']
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise StateError('Redis request failed.') from exc

    async def put(self, key: str, value):
        encrypted = self.cipher.encrypt(json.dumps(value, ensure_ascii=False).encode()).decode()
        await self.redis('SET', key, encrypted, 'EX', STATE_TTL)

    async def get(self, key: str):
        encrypted = await self.redis('GET', key)
        if encrypted is None:
            return None
        try:
            return json.loads(self.cipher.decrypt(encrypted.encode()))
        except (InvalidToken, ValueError) as exc:
            raise StateError('Stored state could not be decoded.') from exc

    async def save_source(self, source_id: str, source: Source):
        if not self.redis_url:
            self.sources[source_id] = source
            return
        await self.put(f'nyoc:source:{source_id}', {
            'options': source.options,
            'tables': [asdict(table) for table in source.schema.tables.values()],
        })

    async def get_source(self, source_id: str) -> Source | None:
        if not self.redis_url:
            return self.sources.get(source_id)
        value = await self.get(f'nyoc:source:{source_id}')
        if value is None:
            return None
        tables = [Table(**{**table, 'keys': tuple(table['keys'])}) for table in value['tables']]
        return Source(value['options'], Schema({(table.schema, table.name): table for table in tables}))

    @staticmethod
    def session_key(source_id: str, session_id: str) -> str:
        digest = sha256(json.dumps([source_id, session_id]).encode()).hexdigest()
        return f'nyoc:session:{digest}'

    async def get_history(self, key: str) -> list[str]:
        if self.redis_url:
            return await self.get(key) or []
        return list(self.histories.get(key, []))

    async def save_history(self, key: str, history: list[str]):
        if self.redis_url:
            await self.put(key, history[-12:])
        else:
            self.histories[key] = history[-12:]

    @asynccontextmanager
    async def session_lock(self, key: str):
        if not self.redis_url:
            async with self.locks.setdefault(key, asyncio.Lock()):
                yield
            return
        lock = key + ':lock'
        token = uuid4().hex
        while await self.redis('SET', lock, token, 'NX', 'EX', 32) != 'OK':
            await asyncio.sleep(0.15)
        try:
            yield
        finally:
            # Only the owner can release a lock; its TTL handles a killed instance.
            try:
                async with asyncio.timeout(1):
                    await self.redis('EVAL', "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end", 1, lock, token)
            except (StateError, TimeoutError):
                pass
