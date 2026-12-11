"""Checksummed generations in an append-only transaction file."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3

from .wire import Rejected, digest, encode


def initialize():
    return {column: {} for column in ('catalog', 'fits', 'rules', 'hosts')}


class Archive:
    def __init__(self, path):
        self.path = str(path)
        self.in_memory = self.path == ':memory:'
        self.memory_connection = sqlite3.connect(':memory:', isolation_level=None) if self.in_memory else None
        if not self.in_memory:
            Path(self.path).resolve().parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            if not self.in_memory:
                db.execute('PRAGMA journal_mode = WAL')
            db.execute('CREATE TABLE IF NOT EXISTS state (generation INTEGER PRIMARY KEY, seal TEXT, body BLOB)')
            empty = initialize()
            db.execute('INSERT OR IGNORE INTO state VALUES (0, ?, ?)', (digest(empty), encode(empty)))

    @contextmanager
    def connect(self):
        db = self.memory_connection if self.in_memory else sqlite3.connect(self.path, isolation_level=None, timeout=8)
        try:
            yield db
        finally:
            if not self.in_memory:
                db.close()

    def call(self, operation, body, changes):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE' if changes else 'BEGIN')
            try:
                generation, checksum, raw = db.execute('SELECT * FROM state ORDER BY generation DESC LIMIT 1').fetchone()
                state = json.loads(raw)
                if digest(state) != checksum:
                    raise Rejected('database-checksum')
                value = operation(state, body)
                if changes:
                    updated = encode(state)
                    if updated != raw:
                        next_row = generation + 1, digest(state), updated
                        db.execute('INSERT INTO state VALUES (?, ?, ?)', next_row)
                        db.execute('DELETE FROM state WHERE generation < ?', (max(0, generation - 2),))
                db.commit()
                return value
            except BaseException:
                db.rollback()
                raise

    def close(self):
        if self.memory_connection is not None:
            self.memory_connection.close()
