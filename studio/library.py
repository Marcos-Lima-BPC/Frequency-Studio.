"""Biblioteca, histórico e fila SQLite com reivindicação transacional."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import sqlite3
from uuid import uuid4

from .project import now


def sha256(path):
    with Path(path).open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def asset(path, details):
    path = Path(path).resolve(strict=True)
    return {'name': path.name, 'path': str(path), 'author': '', 'origin': '', 'url': '',
            'license': '', 'obtained': now(), 'commercial': None, 'modification': None,
            'attribution': '', 'ai': False, 'notes': '', **details, 'sha256': sha256(path)}


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS assets (path TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, name TEXT, project TEXT, output TEXT,
                    options TEXT, status TEXT, message TEXT, created TEXT
                );
                CREATE UNIQUE INDEX IF NOT EXISTS active_output ON jobs(output)
                WHERE status IN ('Na fila', 'Renderizando');
            """)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def register(self, record):
        with self.connect() as conn:
            conn.execute('INSERT OR REPLACE INTO assets VALUES (?,?)',
                         (record['path'], json.dumps(record, ensure_ascii=False)))

    def assets(self):
        with self.connect() as conn:
            return [json.loads(row[0]) for row in conn.execute('SELECT data FROM assets ORDER BY path')]

    def enqueue(self, project, output, options):
        project.validate()
        job_id = str(uuid4())
        with self.connect() as conn:
            conn.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?)',
                         (job_id, project.name, json.dumps(project.data()), str(Path(output).resolve()),
                          json.dumps(options), 'Na fila', '', now()))
        return job_id

    def jobs(self):
        with self.connect() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM jobs ORDER BY created DESC')]

    def claim(self):
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            job = conn.execute("SELECT * FROM jobs WHERE status='Na fila' ORDER BY created LIMIT 1").fetchone()
            if job:
                conn.execute("UPDATE jobs SET status='Renderizando', message='' WHERE id=?", (job['id'],))
                return dict(job)
        return None

    def finish(self, job_id, status, message=''):
        with self.connect() as conn:
            conn.execute('UPDATE jobs SET status=?, message=? WHERE id=?', (status, message, job_id))

    def retry(self, job_id):
        with self.connect() as conn:
            conn.execute("""UPDATE jobs SET status='Na fila', message=''
                            WHERE id=? AND status IN ('Cancelado','Falhou','Interrompido')""", (job_id,))

    def recover(self):
        with self.connect() as conn:
            conn.execute("UPDATE jobs SET status='Interrompido' WHERE status='Renderizando'")
