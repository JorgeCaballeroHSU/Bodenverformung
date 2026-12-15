"""Persistent FIFO training queue, isolated from the research database.

2026-12-15: Adds an independent queue SQLite file, never modifies the
existing experiments database or model implementations. One process holds an
OS file lock and trains one order at a time. Interrupted jobs are NOT retried
because the legacy training function may have committed partial experiments.
Cancellation is supported for pending orders only; active jobs finish normally.
"""
import asyncio
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time


def _path(base):
    return Path(base) / 'training_orders.sqlite3'


def _connect(base):
    conn = sqlite3.connect(_path(base), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA busy_timeout=30000')
    conn.execute('''CREATE TABLE IF NOT EXISTS training_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        model TEXT NOT NULL,
        config_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        started_at TEXT,
        finished_at TEXT,
        result_json TEXT,
        error TEXT
    )''')
    conn.commit()
    return conn


def _public(row, include_result=False):
    if row is None:
        return None
    data = dict(row)
    data['config'] = json.loads(data.pop('config_json'))
    result = data.pop('result_json')
    if include_result:
        data['result'] = json.loads(result) if result else None
    return data


def enqueue_order(base, config):
    with _connect(base) as conn:
        cur = conn.execute('INSERT INTO training_orders (model, config_json) VALUES (?, ?)',
                           (config['model'], json.dumps(config)))
        return _public(conn.execute('SELECT * FROM training_orders WHERE id=?', (cur.lastrowid,)).fetchone())


def list_orders(base):
    with _connect(base) as conn:
        return [_public(r) for r in conn.execute('SELECT * FROM training_orders ORDER BY id DESC LIMIT 100')]


def get_order(base, order_id):
    with _connect(base) as conn:
        return _public(conn.execute('SELECT * FROM training_orders WHERE id=?', (order_id,)).fetchone(), True)


def cancel_order(base, order_id):
    with _connect(base) as conn:
        conn.execute("UPDATE training_orders SET status='cancelled', finished_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending'", (order_id,))
        return _public(conn.execute('SELECT * FROM training_orders WHERE id=?', (order_id,)).fetchone())


def start_worker(base):
    """Spawn a detached worker; its OS lock prevents duplicate execution."""
    _connect(base).close()
    log = open(Path(base) / 'training_worker.log', 'a', encoding='utf-8')
    try:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'worker', str(base)],
                         cwd=str(base), stdin=subprocess.DEVNULL, stdout=log,
                         stderr=subprocess.STDOUT, start_new_session=True)
    finally:
        log.close()


def worker(base):
    lock = open(Path(base) / 'training_worker.lock', 'a+')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    # The lock holder is the sole worker. Never automatically rerun interrupted work.
    with _connect(base) as conn:
        conn.execute("UPDATE training_orders SET status='interrupted', finished_at=CURRENT_TIMESTAMP, error='Worker stopped before completion; check existing experiment records before resubmission.' WHERE status='running'")
    from main import TrainRequest, train_model
    while True:
        with _connect(base) as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute("SELECT * FROM training_orders WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
            if row:
                conn.execute("UPDATE training_orders SET status='running', started_at=CURRENT_TIMESTAMP WHERE id=?", (row['id'],))
            conn.commit()
        if row is None:
            time.sleep(2)
            continue
        try:
            config = TrainRequest(**json.loads(row['config_json']))
            result = asyncio.run(train_model(config))
            with _connect(base) as conn:
                conn.execute("UPDATE training_orders SET status='completed', finished_at=CURRENT_TIMESTAMP, result_json=? WHERE id=?", (json.dumps(result), row['id']))
        except Exception as exc:
            with _connect(base) as conn:
                conn.execute("UPDATE training_orders SET status='failed', finished_at=CURRENT_TIMESTAMP, error=? WHERE id=?", (str(exc)[:3000], row['id']))


if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == 'worker':
    worker(sys.argv[2])
