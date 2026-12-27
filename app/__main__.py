"""Run Uvicorn with the event loop psycopg requires on Windows."""

import argparse
import asyncio
from pathlib import Path
import sys

import uvicorn


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    uvicorn.run('app.main:app', host=args.host, port=args.port, access_log=False, loop='none',
                env_file='.env' if Path('.env').is_file() else None)


if __name__ == '__main__':
    main()
