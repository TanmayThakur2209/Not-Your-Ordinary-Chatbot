"""Replay supplied practice examples, with independent sessions running concurrently."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from time import monotonic

import httpx


async def evaluate(base_url: str, db_url: str, examples: list[dict], concurrency: int):
    sessions = {}
    for example in examples:
        sessions.setdefault(example['session_id'], []).append(example)
    semaphore = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(timeout=65) as client:
        initial_health = await client.get(f'{base_url}/health')
        initial_health.raise_for_status()
        initial_usage = initial_health.json().get('model_usage', {})
        connection = await client.post(f'{base_url}/connect', json={'db_url': db_url})
        connection.raise_for_status()
        source_id = connection.json()['source_id']

        async def run_session(session_id, turns):
            results = []
            async with semaphore:
                for example in sorted(turns, key=lambda turn: turn['turn']):
                    start = monotonic()
                    response = await client.post(f'{base_url}/chat', json={
                        'source_id': source_id, 'session_id': session_id, 'message': example['message'],
                    })
                    elapsed = monotonic() - start
                    response.raise_for_status()
                    result = response.json()
                    valid = (type(result.get('handoff')) is bool and isinstance(result.get('answer'), str)
                             and len(result['answer']) <= 1000 and elapsed < 30)
                    results.append((example, result, elapsed, valid))
            return results

        groups = await asyncio.gather(*(run_session(key, turns) for key, turns in sessions.items()))
        final_health = await client.get(f'{base_url}/health')
        final_health.raise_for_status()
        final_usage = final_health.json().get('model_usage', {})
    rows = sorted((row for group in groups for row in group), key=lambda row: row[0]['no'])
    for example, result, elapsed, valid in rows:
        print(f"\n{example['no']}. {example['message']} ({elapsed:.2f}s, contract={'ok' if valid else 'FAIL'})")
        print(f"Expected: {example['expected_answer']} [handoff={example['handoff']}]")
        print(f"Actual:   {result.get('answer')} [handoff={result.get('handoff')}]")
    print(f'\nValid in-time responses: {sum(row[3] for row in rows)}/{len(rows)}')
    print(f'Handoff flag agreement: {sum(row[0]["handoff"] == row[1].get("handoff") for row in rows)}/{len(rows)}')
    if initial_usage and final_usage:
        print('Model usage (single-instance local test):', {
            key: value - initial_usage.get(key, 0) for key, value in final_usage.items()
        })
    print('Review factual answer accuracy against expected answers manually.')


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--db-url', default=os.environ.get('PRACTICE_DB_URL'))
    parser.add_argument('--examples', type=Path, required=True)
    parser.add_argument('--concurrency', type=int, default=3)
    args = parser.parse_args()
    if not args.db_url or args.concurrency < 1:
        parser.error('Set PRACTICE_DB_URL and use positive concurrency.')
    examples = json.loads(args.examples.read_text(encoding='utf-8-sig'))
    asyncio.run(evaluate(args.base_url.rstrip('/'), args.db_url, examples, args.concurrency))


if __name__ == '__main__':
    main()
