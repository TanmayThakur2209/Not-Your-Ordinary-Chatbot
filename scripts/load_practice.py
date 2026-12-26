"""Load the competition workbook into a fresh local Postgres database."""

import argparse
import os
from pathlib import Path

from openpyxl import load_workbook
import psycopg
from psycopg import sql


def load(db_url: str, schema_path: Path, workbook_path: Path):
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        with psycopg.connect(db_url) as connection:
            connection.execute(schema_path.read_text(encoding='utf-8-sig'))
            tables = {row[0] for row in connection.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
            )}
            for sheet in workbook:
                if sheet.title not in tables:
                    continue
                records = sheet.values
                columns = next(records)
                insert = sql.SQL('INSERT INTO {} ({}) VALUES ({})').format(
                    sql.Identifier(sheet.title),
                    sql.SQL(', ').join(map(sql.Identifier, columns)),
                    sql.SQL(', ').join(sql.Placeholder() for _ in columns),
                )
                with connection.cursor() as cursor:
                    cursor.executemany(insert, records)
                    print(f'{sheet.title}: {cursor.rowcount} rows')
    finally:
        workbook.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schema', type=Path, required=True)
    parser.add_argument('--workbook', type=Path, required=True)
    parser.add_argument('--db-url', default=os.environ.get('PRACTICE_DB_URL'))
    args = parser.parse_args()
    if not args.db_url:
        parser.error('Set PRACTICE_DB_URL or pass --db-url.')
    load(args.db_url, args.schema, args.workbook)


if __name__ == '__main__':
    main()
