"""Penyimpanan riwayat percakapan menggunakan SQLite (modul bawaan Python)."""
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SKEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT    NOT NULL,
    theme       TEXT    NOT NULL,
    sender      TEXT    NOT NULL CHECK (sender IN ('user', 'bot')),
    text        TEXT    NOT NULL,
    intent      TEXT,
    score       REAL,
    created_at  TIMESTAMP DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_session_theme ON messages (session_id, theme);
"""


class ChatHistory:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        with self._connect() as conn:
            conn.executescript(SKEMA)

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row          # baris bisa diakses seperti dict
        return conn

    def add(self, session_id, theme, sender, text, intent=None, score=None):
        sql = ("INSERT INTO messages (session_id, theme, sender, text, intent, score) "
               "VALUES (?, ?, ?, ?, ?, ?)")    # parameter ? mencegah SQL injection
        with self._connect() as conn:
            conn.execute(sql, (session_id, theme, sender, text, intent, score))

    def get(self, session_id, theme, limit=50):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT sender, text, intent, score, created_at FROM messages "
                "WHERE session_id = ? AND theme = ? ORDER BY id DESC LIMIT ?",
                (session_id, theme, limit),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def clear(self, session_id, theme):
        with self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE session_id = ? AND theme = ?",
                         (session_id, theme))

    def stats(self, theme):
        """Jumlah pertanyaan pengguna per intent (bahan evaluasi)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT COALESCE(intent, '(tidak dikenali)') AS intent, COUNT(*) AS jumlah "
                "FROM messages WHERE theme = ? AND sender = 'user' "
                "GROUP BY intent ORDER BY jumlah DESC",
                (theme,),
            ).fetchall()
        return [dict(r) for r in rows]

    def unknown_questions(self, theme, limit=20):
        """Pertanyaan pengguna terbaru yang tidak dikenali bot (kandidat pola baru)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT text, score, created_at FROM messages "
                "WHERE theme = ? AND sender = 'user' AND intent IS NULL "
                "ORDER BY id DESC LIMIT ?",
                (theme, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def summary(self, theme):
        """Ringkasan angka untuk halaman admin."""
        with self._connect() as conn:
            r = conn.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN intent IS NULL THEN 1 ELSE 0 END) AS gagal, "
                "COUNT(DISTINCT session_id) AS sesi "
                "FROM messages WHERE theme = ? AND sender = 'user'",
                (theme,),
            ).fetchone()
        total, gagal = r["total"] or 0, r["gagal"] or 0
        return {"total": total, "tidak_dikenali": gagal, "sesi": r["sesi"] or 0,
                "persen_dikenali": round(100 * (total - gagal) / total, 1) if total else 0.0}

    def recent_activity(self, theme: str, limit: int = 12) -> list[dict]:
        """Aktivitas pertanyaan pengguna terbaru untuk tabel analitik."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT text, intent, score, created_at FROM messages "
                "WHERE theme = ? AND sender = 'user' ORDER BY id DESC LIMIT ?",
                (theme, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def daily_counts(self, theme: str, days: int = 7) -> list[dict]:
        """Jumlah pertanyaan pengguna per hari selama N hari terakhir."""
        hari_labels = ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")
        today = date.today()
        start_day = today - timedelta(days=days - 1)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DATE(created_at) AS tgl, COUNT(*) AS jumlah "
                "FROM messages WHERE theme = ? AND sender = 'user' "
                "AND DATE(created_at) >= ? GROUP BY DATE(created_at)",
                (theme, start_day.isoformat()),
            ).fetchall()
        counts_map = {r["tgl"]: int(r["jumlah"]) for r in rows if r["tgl"]}
        result = []
        for offset in range(days):
            d = start_day + timedelta(days=offset)
            result.append({
                "date": d.isoformat(),
                "label": hari_labels[d.weekday()],
                "count": counts_map.get(d.isoformat(), 0),
            })
        return result
