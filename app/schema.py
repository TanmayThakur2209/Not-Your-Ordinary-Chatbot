from dataclasses import dataclass
import re

import psycopg


@dataclass(frozen=True)
class Table:
    schema: str
    name: str
    columns: dict[str, str]
    keys: tuple[str, ...]

    @property
    def private_columns(self) -> set[str]:
        personal_table = re.search(
            r"customer|client|patient|member|user|account|person|people|guest|employee|subscriber|buyer|student|resident|tenant|visitor|passenger",
            self.name, re.I,
        )
        private = set()
        for column in self.columns:
            name = column.lower()
            if re.search(r"password|passwd|secret|token|credit_?card|card_?number|ssn|aadhaar|passport|pin_?hash|cvv|api_?key|private_?key|bank_?account|tax_?id|national_?id", name):
                private.add(column)
            elif personal_table and re.search(
                r"(^name$|full_?name|first_?name|last_?name|given_?name|surname|phone|mobile|email|address|birth|contact|handle)", name
            ):
                private.add(column)
        return private


@dataclass(frozen=True)
class Schema:
    tables: dict[tuple[str, str], Table]

    def describe(self) -> str:
        lines = []
        for table in self.tables.values():
            name = f'{quote(table.schema)}.{quote(table.name)}'
            private = table.private_columns
            columns = ', '.join(
                f'{quote(column)} {kind}' + (' [PRIVATE: forbidden]' if column in private else '')
                for column, kind in table.columns.items()
            )
            lines.append(f'{name} ({columns})')
            lines.extend(f'  {key}' for key in table.keys)
        return '\n'.join(lines)


def quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


async def discover(connection: psycopg.AsyncConnection) -> Schema:
    """Discover accessible relations and their declared keys, without reading rows."""
    async with connection.transaction():
        await connection.execute('SET TRANSACTION READ ONLY')
        await connection.execute("SET LOCAL statement_timeout = '12s'")
        await connection.execute('SET LOCAL search_path = pg_catalog')
        rows = await (await connection.execute('''
            SELECT n.nspname, c.relname, a.attname,
                   pg_catalog.format_type(a.atttypid, a.atttypmod)
            FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
            WHERE c.relkind IN ('r', 'p', 'v', 'm')
              AND a.attnum > 0 AND NOT a.attisdropped
              AND n.nspname <> 'information_schema'
              AND n.nspname NOT LIKE 'pg_%'
              AND pg_catalog.has_schema_privilege(n.oid, 'USAGE')
              AND pg_catalog.has_column_privilege(c.oid, a.attnum, 'SELECT')
            ORDER BY n.nspname, c.relname, a.attnum
        ''')).fetchall()
        constraints = await (await connection.execute('''
            SELECT n.nspname, c.relname, pg_catalog.pg_get_constraintdef(k.oid)
            FROM pg_catalog.pg_constraint k
            JOIN pg_catalog.pg_class c ON c.oid = k.conrelid
            JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
            WHERE k.contype IN ('p', 'f', 'u')
              AND n.nspname <> 'information_schema'
              AND n.nspname NOT LIKE 'pg_%'
              AND pg_catalog.has_table_privilege(c.oid, 'SELECT')
            ORDER BY n.nspname, c.relname, k.conname
        ''')).fetchall()
    columns: dict[tuple[str, str], dict[str, str]] = {}
    keys: dict[tuple[str, str], list[str]] = {}
    for namespace, table, column, kind in rows:
        columns.setdefault((namespace, table), {})[column] = kind
    for namespace, table, definition in constraints:
        keys.setdefault((namespace, table), []).append(definition)
    return Schema({
        (namespace, table): Table(namespace, table, fields, tuple(keys.get((namespace, table), [])))
        for (namespace, table), fields in columns.items()
    })
