from concurrent.futures import ThreadPoolExecutor
import json
import os

from fastapi.testclient import TestClient
import pytest

from app.main import app


class ScriptedModel:
    """A deterministic stand-in that consumes real database query results."""

    async def complete(self, messages):
        request = json.loads(messages[1]['content'])
        question = request['current_question']
        history = request['previous_customer_messages']
        if question == 'Please refund my order':
            return {'answer': 'Team member will help.', 'handoff': True}
        if len(messages) == 2:
            if question == 'When does Koramangala open?':
                return {'queries': ["SELECT opens_at FROM public.stores WHERE store_name ILIKE '%Koramangala%'"]}
            if question == 'And when does it close?' and history == ['When does Koramangala open?']:
                return {'queries': ["SELECT closes_at FROM public.stores WHERE store_name ILIKE '%Koramangala%'"]}
            if question == 'How many seats does the Atlas room have?':
                assert 'venue' in request['schema'] and 'PRIMARY KEY' in request['schema']
                return {'queries': ["SELECT format('%s has %s seats.', label, capacity) AS answer FROM venue.spaces WHERE label = 'Atlas'"], 'direct': True}
            return {'answer': 'Need a human.', 'handoff': True}
        result = json.loads(messages[-1]['content'])['query_results'][0]['result']
        return {'answer': str(result['rows'][0][0]), 'handoff': False}


def post_chat(client, source, session, message):
    response = client.post('/chat', json={'source_id': source, 'session_id': session, 'message': message})
    assert response.status_code == 200
    assert set(response.json()) == {'answer', 'handoff'}
    return response.json()


def connect(client, url):
    response = client.post('/connect', json={'db_url': url})
    assert response.status_code == 200, response.text
    assert set(response.json()) == {'source_id'}
    return response.json()['source_id']


def test_unknown_source_hands_off():
    with TestClient(app) as client:
        assert post_chat(client, 'unknown', 's', 'hello')['handoff'] is True


def test_frontend_and_assets_are_available():
    with TestClient(app) as client:
        response = client.get('/')
        assert response.status_code == 200
        assert '/assets/style.css' in response.text
        assert '/assets/chat.js' in response.text
        assert client.get('/assets/style.css').status_code == 200
        assert client.get('/assets/chat.js').status_code == 200


@pytest.mark.skipif(not os.getenv('TEST_DB_URL'), reason='requires local practice Postgres')
def test_practice_db_and_session_isolation():
    with TestClient(app) as client:
        app.state.model = ScriptedModel()
        source = connect(client, os.environ['TEST_DB_URL'])
        second = connect(client, os.environ['TEST_DB_URL'])
        assert source != second
        assert post_chat(client, source, 's', 'When does Koramangala open?') == {'answer': '10:30:00', 'handoff': False}
        assert post_chat(client, source, 's', 'And when does it close?') == {'answer': '21:00:00', 'handoff': False}
        assert post_chat(client, second, 's', 'And when does it close?')['handoff'] is True
        assert post_chat(client, source, 'another', 'And when does it close?')['handoff'] is True
        with ThreadPoolExecutor(max_workers=4) as executor:
            responses = list(executor.map(lambda i: post_chat(client, source, str(i), 'When does Koramangala open?'), range(4)))
        assert all(answer == {'answer': '10:30:00', 'handoff': False} for answer in responses)
        assert post_chat(client, source, 's', 'Please refund my order')['handoff'] is True


@pytest.mark.skipif(not os.getenv('TEST_UNSEEN_DB_URL'), reason='requires the independent venue database')
def test_independent_schema():
    with TestClient(app) as client:
        app.state.model = ScriptedModel()
        source = connect(client, os.environ['TEST_UNSEEN_DB_URL'])
        assert post_chat(client, source, 's', 'How many seats does the Atlas room have?') == {'answer': 'Atlas has 42 seats.', 'handoff': False}
