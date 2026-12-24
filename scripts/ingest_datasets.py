"""Load the SmartRetail snapshot into PostgreSQL using Psycopg 3."""

import argparse
import os
import sys
from getpass import getpass
from pathlib import Path

import psycopg
from psycopg import sql

from validate_datasets import load_validated


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "sql" / "001_smartretail.sql"
DATABASE = "simuworld"


def create_database(options):
    # PostgreSQL requires CREATE DATABASE outside a transaction.
    with psycopg.connect(dbname="postgres", autocommit=True, **options) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,)
        ).fetchone()
        if not exists:
            conn.execute("CREATE DATABASE simuworld")
            print("Created database simuworld.")


def import_table(cursor, name, frame):
    target = sql.Identifier("public", name)
    fields = sql.SQL(", ").join(map(sql.Identifier, frame.columns))
    cursor.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(target))
    cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(target))
    current = cursor.fetchone()[0]
    if current and current != len(frame):
        raise ValueError(f"{name}: existing row count differs. Import cancelled.")

    # On a repeat run, compare the full snapshot without updating business records.
    destination = target
    if current:
        destination = sql.Identifier("incoming_" + name)
        cursor.execute(sql.SQL(
            "CREATE TEMP TABLE {} (LIKE {} INCLUDING ALL) ON COMMIT DROP"
        ).format(destination, target))

    with cursor.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(destination, fields)) as copy:
        for row in frame.itertuples(index=False, name=None):
            copy.write_row(row)

    if current:
        cursor.execute(sql.SQL("""
            SELECT EXISTS (
                SELECT {fields} FROM {incoming}
                EXCEPT ALL
                SELECT {fields} FROM {target}
            )
        """).format(fields=fields, incoming=destination, target=target))
        if cursor.fetchone()[0]:
            raise ValueError(f"{name}: existing data differs. Import cancelled.")

    cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(target))
    if cursor.fetchone()[0] != len(frame):
        raise ValueError(f"{name}: row count mismatch after import.")
    return "matched" if current else "loaded"


def ingest(tables, options):
    with psycopg.connect(dbname=DATABASE, **options) as conn, conn.cursor() as cursor:
        cursor.execute("SET LOCAL search_path TO public")
        cursor.execute("SET LOCAL lock_timeout = '10s'")
        cursor.execute(SCHEMA.read_text(encoding="utf-8"))
        statuses = {name: import_table(cursor, name, frame) for name, frame in tables.items()}
        cursor.execute("SELECT sum(total_amount) FROM public.sales")
        revenue = cursor.fetchone()[0]
        if revenue != tables["sales"].total_amount.sum():
            raise ValueError("Database revenue differs from sales.csv.")
    for name, status in statuses.items():
        print(f"{name}: {len(tables[name]):,} rows {status}")
    print(f"Verified {DATABASE} revenue: INR {revenue:,.2f}")


def verify_import(tables, options):
    """Read the committed snapshot from a fresh connection."""
    with psycopg.connect(dbname=DATABASE, **options) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        for name, frame in tables.items():
            query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("public", name))
            if conn.execute(query).fetchone()[0] != len(frame):
                raise ValueError(f"{name}: committed row count differs from the CSV.")
        count, start, end, revenue = conn.execute("""
            SELECT count(*), min(s.date), max(s.date), sum(s.total_amount)
            FROM public.sales AS s
            JOIN public.customers AS c ON (s.customer_id, s.store_id) = (c.customer_id, c.store_id)
            JOIN public.products AS p ON p.product_id = s.product_id
            JOIN public.inventory AS i ON (s.store_id, s.product_id) = (i.store_id, i.product_id)
        """).fetchone()
        if count != len(tables["sales"]) or revenue != tables["sales"].total_amount.sum():
            raise ValueError("Post-import sales join differs from sales.csv.")
        print(f"Verified all 10 committed tables and {count:,} linked sales from {start} to {end}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "datasets")
    parser.add_argument("--host", default=os.getenv("PGHOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=os.getenv("PGPORT", "5432"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "postgres"))
    parser.add_argument("--password", action="store_true", help="Prompt privately for the password")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--create-database", action="store_true", help="Create simuworld if missing")
    mode.add_argument("--validate-only", action="store_true", help="Check CSVs and exit before connecting")
    args = parser.parse_args()
    tables = load_validated(args.data_dir)
    print(f"Validated {sum(map(len, tables.values())):,} rows across {len(tables)} CSV files.")
    if args.validate_only:
        return

    options = dict(host=args.host, port=args.port, user=args.user, connect_timeout=5)
    if args.password:
        options["password"] = getpass(f"PostgreSQL password for {args.user}: ")
    if args.create_database:
        create_database(options)
    ingest(tables, options)
    verify_import(tables, options)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, psycopg.Error) as exc:
        sys.exit(f"Import failed: {exc}")
