"""Журнал SQLite: події діалогу для аналітики (ЛР5) та звернення до консультанта."""
import sqlite3
from datetime import datetime


class Journal:
    def __init__(self, path="chat.db"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY, session_id TEXT, time TEXT,
                event TEXT,    -- start, message, state, nlu, error, end
                state TEXT,    -- S0-S14 або К1-К4
                detail TEXT);  -- кнопка/текст, намір, тема; сам текст повідомлення не зберігається
            CREATE TABLE IF NOT EXISTS requests(
                id INTEGER PRIMARY KEY, session_id TEXT, time TEXT,
                name TEXT, email TEXT, issue TEXT);
        """)

    def event(self, session_id, event, state="", detail=""):
        self._insert("events(session_id, time, event, state, detail)", session_id, event, state, detail)

    def request(self, session_id, name, email, issue):
        return self._insert("requests(session_id, time, name, email, issue)", session_id, name, email, issue)

    def _insert(self, target, session_id, *values):
        with self.db:
            row = (session_id, datetime.now().isoformat(timespec="milliseconds"), *values)
            return self.db.execute(f"INSERT INTO {target} VALUES({','.join('?' * len(row))})", row).lastrowid
