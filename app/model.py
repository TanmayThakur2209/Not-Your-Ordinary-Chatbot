import asyncio
import json
import logging
import os
import re

import httpx


class ModelError(RuntimeError):
    pass


class ChatModel:
    """Minimal OpenAI-compatible chat-completions client."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        account_id = os.getenv('CLOUDFLARE_ACCOUNT_ID', '')
        self.base_url = (os.getenv('LLM_BASE_URL') or f'https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1').rstrip('/')
        self.model = os.getenv('LLM_MODEL', '@cf/zai-org/glm-4.7-flash')
        self.cloudflare = self.base_url.startswith('https://api.cloudflare.com/client/v4/accounts/')
        provider_key = {
            'https://api.cerebras.ai/v1': 'CEREBRAS_API_KEY',
            'https://api.groq.com/openai/v1': 'GROQ_API_KEY',
            'https://api.openai.com/v1': 'OPENAI_API_KEY',
        }.get(self.base_url, 'CLOUDFLARE_API_TOKEN' if self.cloudflare else None)
        self.api_key = os.getenv('LLM_API_KEY') or (os.getenv(provider_key, '') if provider_key else '')
        self.usage = {'calls': 0, 'prompt_tokens': 0, 'completion_tokens': 0}
        self.configured = bool(self.api_key or provider_key is None)
        if self.cloudflare:
            self.configured = self.configured and bool(re.fullmatch(
                r'https://api\.cloudflare\.com/client/v4/accounts/[a-fA-F0-9]{32}/ai/v1', self.base_url,
            ))

    async def complete(self, messages: list[dict]) -> dict:
        if not self.configured:
            raise ModelError('Model configuration is missing.')
        body = {
            'model': self.model,
            'messages': messages,
            'temperature': 0,
            'max_tokens': 1100,
            'response_format': {'type': 'json_object'},
        }
        if self.base_url == 'https://api.openai.com/v1':
            body['store'] = False
        elif self.base_url == 'https://api.cerebras.ai/v1':
            body.pop('max_tokens')
            body['max_completion_tokens'] = 2000
            body['reasoning_effort'] = os.getenv('LLM_REASONING_EFFORT', 'low')
        elif self.base_url == 'https://api.groq.com/openai/v1':
            body.pop('max_tokens')
            body['max_completion_tokens'] = 1400
            if self.model in {'openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'qwen/qwen3.8-27b'}:
                body['reasoning_effort'] = os.getenv('LLM_REASONING_EFFORT', 'low')
                body['reasoning_format'] = 'parsed'
        elif self.cloudflare:
            body.pop('max_tokens')
            body['max_completion_tokens'] = 1600
            body['store'] = False
            if self.model == '@cf/zai-org/glm-4.7-flash':
                body['chat_template_kwargs'] = {'enable_thinking': os.getenv('LLM_REASONING_EFFORT', 'low') in {'medium', 'high'}}
        headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}
        try:
            for attempt in range(2):
                response = await self.client.post(f'{self.base_url}/chat/completions', json=body, headers=headers)
                if attempt or response.status_code not in {429, 500, 502, 503, 504}:
                    break
                try:
                    delay = float(response.headers.get('Retry-After', '0.5'))
                except ValueError:
                    delay = 0.5
                if not 0 <= delay <= 2:
                    break
                await asyncio.sleep(delay)
            response.raise_for_status()
            payload = response.json()
            self.usage['calls'] += 1
            usage = payload.get('usage') or {}
            for field in ('prompt_tokens', 'completion_tokens'):
                if type(usage.get(field)) is int:
                    self.usage[field] += usage[field]
            content = payload['choices'][0]['message']['content']
            result = json.loads(content)
            if not isinstance(result, dict):
                raise ValueError
            return result
        except httpx.HTTPStatusError as exc:
            logging.getLogger(__name__).warning('Model provider returned HTTP %s', exc.response.status_code)
            raise ModelError('Model request failed.') from exc
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
            logging.getLogger(__name__).warning('Model response could not be used.')
            raise ModelError('Model request failed.') from exc
