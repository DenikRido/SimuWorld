"""Persist each complete round independently of the read-only retail snapshot."""

from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from psycopg.types.json import Jsonb

from .connection import connect


SCHEMA = Path(__file__).resolve().parents[3] / "sql" / "002_customer_simulations.sql"


@contextmanager
def customer_run(password, decision, profiles):
    run_id = uuid4()
    with connect(password=password) as conn:
        conn.autocommit = True
        with conn.transaction():
            conn.execute(SCHEMA.read_text(encoding="utf-8"))
            conn.execute("""
                INSERT INTO public.customer_simulations (run_id, decision, profiles, status)
                VALUES (%s, %s, %s, 'running')
            """, (run_id, Jsonb(decision.model_dump(mode="json")),
                  Jsonb([p.model_dump(mode="json") for p in profiles])))
        try:
            yield conn, run_id
        except BaseException:
            conn.execute("UPDATE public.customer_simulations SET status='failed' WHERE run_id=%s", (run_id,))
            raise


def record_round(conn, run_id, events, results=None):
    with conn.transaction(), conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO public.customer_events
                (run_id, environment, segment, start_day, end_day, tools, action, outcome)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, [
            (run_id, event.environment, event.segment, event.start_day, event.end_day,
             Jsonb(event.tools), Jsonb(event.action.model_dump(mode="json")),
             Jsonb(event.outcome.model_dump(mode="json"))) for event in events
        ])
        if results is not None:
            cursor.execute("""
                UPDATE public.customer_simulations SET status='completed', results=%s WHERE run_id=%s
            """, (Jsonb({key: result.model_dump(mode="json") for key, result in results.items()}), run_id))
