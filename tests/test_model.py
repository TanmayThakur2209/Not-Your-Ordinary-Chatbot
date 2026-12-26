import asyncio
import json

import httpx

from app.assistant import final_answer
from app.model import ChatModel


def test_cerebras_request_and_retry(monkeypatch):
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setenv('LLM_BASE_URL', 'https://api.cerebras.ai/v1')
    monkeypatch.setenv('LLM_MODEL', 'qwen-3.8-27b')
    attempts = 0

    def endpoint(request):
        nonlocal attempts
        attempts += 1
        assert request.url.path == '/v1/chat/completions'
        assert request.headers['Authorization'] == 'Bearer test-key'
        body = json.loads(request.content)
        assert body['model'] == 'qwen-3.8-27b'
        assert body['response_format'] == {'type': 'json_object'}
        assert 'max_completion_tokens' in body and 'max_tokens' not in body
        if attempts == 1:
            return httpx.Response(429, headers={'Retry-After': '0'})
        return httpx.Response(200, json={'choices': [{'message': {'content': '{"queries":["SELECT 1"]}'}}]})

    async def verify():
        async with httpx.AsyncClient(transport=httpx.MockTransport(endpoint)) as client:
            result = await ChatModel(client).complete([{'role': 'user', 'content': 'question'}])
            assert result == {'queries': ['SELECT 1']}
    asyncio.run(verify())
    assert attempts == 2


def test_fact_answer_requires_successful_query():
    assert final_answer({'answer': 'It costs 10', 'handoff': False}, False) is None
    assert final_answer({'answer': 'It costs 10', 'handoff': 'false'}, True) is None
    assert final_answer({'answer': 'It costs 10', 'handoff': False}, True) == {'answer': 'It costs 10', 'handoff': False}
    assert final_answer({'answer': 'Please contact us', 'handoff': True}, False)['handoff'] is True


def test_cloudflare_request(monkeypatch):
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setenv('LLM_BASE_URL', '')
    monkeypatch.setenv('LLM_MODEL', '@cf/zai-org/glm-4.7-flash')
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'a' * 32)

    def endpoint(request):
        assert request.url.path == f'/client/v4/accounts/{"a" * 32}/ai/v1/chat/completions'
        body = json.loads(request.content)
        assert body['model'] == '@cf/zai-org/glm-4.7-flash'
        assert body['store'] is False
        assert body['response_format'] == {'type': 'json_object'}
        return httpx.Response(200, json={'choices': [{'message': {'content': '{"answer":"Team will help","handoff":true}'}}]})

    async def verify():
        async with httpx.AsyncClient(transport=httpx.MockTransport(endpoint)) as client:
            model = ChatModel(client)
            assert model.configured
            assert (await model.complete([{'role': 'user', 'content': 'question'}]))['handoff'] is True

    asyncio.run(verify())
