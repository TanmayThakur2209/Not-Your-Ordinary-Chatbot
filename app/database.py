import asyncio
import ipaddress
import json
import math
import os
import socket
from urllib.parse import parse_qsl, unquote, urlsplit

import psycopg

from app.schema import Schema
from app.sql_guard import UnsafeQuery, validate_select


MAX_ROWS = 60
MAX_RESULT_CHARS = 12000


def connection_options(url: str) -> dict:
    """Accept ordinary Postgres URLs without allowing libpq file/service options."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ('postgresql', 'postgres') or not parsed.hostname or not parsed.path.strip('/'):
            raise ValueError
        if parsed.fragment or not parsed.username:
            raise ValueError
        parameters = dict(parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True))
        if set(parameters) - {'sslmode', 'channel_binding', 'application_name'}:
            raise ValueError
        if parameters.get('sslmode', 'prefer') not in {'disable', 'allow', 'prefer', 'require', 'verify-ca', 'verify-full'}:
            raise ValueError
        if parameters.get('channel_binding', 'prefer') not in {'disable', 'prefer', 'require'}:
            raise ValueError
        return {
            'host': parsed.hostname,
            'port': parsed.port or 5432,
            'dbname': unquote(parsed.path[1:]),
            'user': unquote(parsed.username),
            'password': unquote(parsed.password or ''),
            'connect_timeout': 5,
            'application_name': 'nyoc-assistant',
            **parameters,
        }
    except (ValueError, TypeError) as exc:
        raise ValueError('Provide a standard PostgreSQL connection URL.') from exc


async def open_connection(options: dict) -> psycopg.AsyncConnection:
    if os.getenv('VERCEL'):
        # Public deployments accept untrusted connection URLs. Pin a resolved
        # public address to prevent reaching private or metadata endpoints.
        addresses = await asyncio.get_running_loop().getaddrinfo(
            options['host'], options['port'], type=socket.SOCK_STREAM,
        )
        public = [address for address in addresses if ipaddress.ip_address(address[4][0]).is_global]
        if not public or len(public) != len(addresses):
            raise OSError('The database must have a public network address.')
        address = next((item for item in public if item[0] == socket.AF_INET), public[0])
        options = {**options, 'hostaddr': address[4][0]}
    return await psycopg.AsyncConnection.connect(**options)


async def run_query(connection: psycopg.AsyncConnection, schema: Schema, statement: str, direct: bool = False) -> dict:
    try:
        query = validate_select(statement, schema, direct=direct)
    except UnsafeQuery as exc:
        return {'error': str(exc)}

    try:
        async with connection.transaction():
            await connection.execute('SET TRANSACTION READ ONLY')
            await connection.execute("SET LOCAL statement_timeout = '4s'")
            await connection.execute("SET LOCAL lock_timeout = '1s'")
            # All database relations must be explicitly schema-qualified.
            await connection.execute('SET LOCAL search_path = pg_catalog')
            cursor = await connection.execute(f'SELECT * FROM ({query}) AS bounded_result LIMIT {MAX_ROWS + 1}')
            columns = [column.name for column in cursor.description]
            rows = await cursor.fetchall()
    except psycopg.Error as exc:
        # Avoid returning database error details that could include private values.
        return {'error': f'PostgreSQL rejected the query (SQLSTATE {exc.sqlstate or "unknown"}). Check syntax, types and schema.'}

    result = {'columns': columns, 'rows': [], 'truncated': len(rows) > MAX_ROWS}
    size = 0
    for row in rows[:MAX_ROWS]:
        values = []
        for value in row:
            if isinstance(value, float) and not math.isfinite(value):
                values.append(str(value))
            elif value is None or isinstance(value, (bool, int, float)):
                values.append(value)
            else:
                value = str(value)
                if len(value) > 2000:
                    value = value[:2000]
                    result['truncated'] = True
                values.append(value)
        size += len(json.dumps(values, ensure_ascii=False))
        if size > MAX_RESULT_CHARS:
            result['truncated'] = True
            break
        result['rows'].append(values)
    return result
