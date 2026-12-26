import asyncio
import json

from cryptography.fernet import Fernet
import httpx

from app.schema import Schema, Table
from app.state import Source, State


def test_shared_encrypted_state(monkeypatch):
    monkeypatch.setenv('UPSTASH_REDIS_REST_URL', 'https://redis.example')
    monkeypatch.setenv('UPSTASH_REDIS_REST_TOKEN', 'test-token')
    monkeypatch.setenv('STATE_ENCRYPTION_KEY', Fernet.generate_key().decode())
    values = {}

    def redis(request):
        assert request.headers['Authorization'] == 'Bearer test-token'
        command, key, *args = json.loads(request.content)
        if command == 'SET':
            if 'NX' in args and key in values:
                return httpx.Response(200, json={'result': None})
            values[key] = args[0]
            return httpx.Response(200, json={'result': 'OK'})
        if command == 'GET':
            return httpx.Response(200, json={'result': values.get(key)})
        if command == 'EVAL':
            _, lock, token = args
            if values.get(lock) == token:
                del values[lock]
                return httpx.Response(200, json={'result': 1})
            return httpx.Response(200, json={'result': 0})
        raise AssertionError(command)

    async def verify():
        async with httpx.AsyncClient(transport=httpx.MockTransport(redis)) as client:
            first, second = State(client), State(client)
            table = Table('venue', 'spaces', {'capacity': 'int'}, ('PRIMARY KEY (id)',))
            source = Source({'password': 'private-password'}, Schema({('venue', 'spaces'): table}))
            await first.save_source('a', source)
            restored = await second.get_source('a')
            assert restored.options == source.options
            assert restored.schema.tables[('venue', 'spaces')].columns == table.columns
            key = first.session_key('a', 's')
            await first.save_history(key, ['customer question'])
            assert await second.get_history(key) == ['customer question']
            assert await second.get_history(second.session_key('b', 's')) == []
            assert all('private-password' not in value and 'customer question' not in value for value in values.values())
            entered = asyncio.Event()

            async def acquire_second():
                async with second.session_lock(key):
                    entered.set()

            async with first.session_lock(key):
                task = asyncio.create_task(acquire_second())
                await asyncio.sleep(0.05)
                assert not entered.is_set()
            await task
            assert entered.is_set()

    asyncio.run(verify())
