"""Read a consistent snapshot of the PostgreSQL data imported in Step 3."""

import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row


def connect(*, password=None):
    return psycopg.connect(
        dbname="simuworld",
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=os.getenv("PGPORT", "5432"),
        user=os.getenv("PGUSER", "postgres"),
        password=password,
        connect_timeout=5,
        row_factory=dict_row,
    )


@contextmanager
def business_snapshot(*, password=None):
    with connect(password=password) as conn:
        conn.read_only = True
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        yield conn
