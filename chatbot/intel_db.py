"""Penyimpanan data intelijen ancaman siber hasil perayapan (SQLite).

Semua tabel di sini diisi oleh `scraper.py` dari sumber publik nyata
(OpenPhish, Phishing Army, CISA KEV, Have I Been Pwned, TurnBackHoax,
Tranco, IANA, Public Suffix List). Aplikasi web hanya membaca.
"""
import csv
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SKEMA = """
CREATE TABLE IF NOT EXISTS phishing_urls (
    url         TEXT PRIMARY KEY,
    host        TEXT NOT NULL,
    source      TEXT NOT NULL,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_phish_url_host ON phishing_urls (host);

CREATE TABLE IF NOT EXISTS phishing_domains (
    domain      TEXT PRIMARY KEY,
    tld         TEXT NOT NULL,
    source      TEXT NOT NULL,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_phish_domain_tld ON phishing_domains (tld);

CREATE TABLE IF NOT EXISTS legit_domains (
    domain      TEXT PRIMARY KEY,
    label       TEXT NOT NULL,
    tld         TEXT NOT NULL,
    rank        INTEGER NOT NULL,
    source      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_legit_label ON legit_domains (label);

CREATE TABLE IF NOT EXISTS tlds (
    tld         TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS public_suffixes (
    suffix      TEXT PRIMARY KEY,
    section     TEXT NOT NULL CHECK (section IN ('ICANN', 'PRIVATE'))
);

CREATE TABLE IF NOT EXISTS kev (
    cve_id              TEXT PRIMARY KEY,
    vendor              TEXT NOT NULL,
    product             TEXT NOT NULL,
    name                TEXT NOT NULL,
    date_added          TEXT NOT NULL,
    short_description   TEXT,
    required_action     TEXT,
    due_date            TEXT,
    ransomware_use      TEXT,
    cwes                TEXT
);
CREATE INDEX IF NOT EXISTS idx_kev_vendor ON kev (vendor);
CREATE INDEX IF NOT EXISTS idx_kev_date ON kev (date_added);

CREATE TABLE IF NOT EXISTS breaches (
    name            TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    domain          TEXT,
    breach_date     TEXT,
    added_date      TEXT,
    pwn_count       INTEGER,
    data_classes    TEXT,
    is_verified     INTEGER,
    description     TEXT
);

CREATE TABLE IF NOT EXISTS scam_reports (
    link        TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    published   TEXT,
    summary     TEXT,
    categories  TEXT,
    source      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scam_published ON scam_reports (published);

CREATE TABLE IF NOT EXISTS sync_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    status      TEXT NOT NULL,
    rows        INTEGER DEFAULT 0,
    message     TEXT,
    started_at  TEXT NOT NULL,
    finished_at TEXT
);
"""

# Nama sumber yang tampil di antarmuka dan laporan
SUMBER = {
    "openphish": "OpenPhish Community Feed",
    "phishing_army": "Phishing Army Blocklist",
    "tranco": "Tranco Top Sites",
    "iana_tld": "IANA Root Zone TLD",
    "public_suffix": "Mozilla Public Suffix List",
    "cisa_kev": "CISA Known Exploited Vulnerabilities",
    "hibp_breaches": "Have I Been Pwned Breach Catalog",
    "turnbackhoax": "TurnBackHoax.id (Mafindo)",
}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class ThreatIntelDB:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SKEMA)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ------------------------------------------------------------------ #
    # Penulisan (dipakai scraper)
    # ------------------------------------------------------------------ #
    def upsert_phishing_urls(self, rows: list[dict], source: str) -> int:
        ts = now_iso()
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO phishing_urls (url, host, source, first_seen, last_seen) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(url) DO UPDATE SET last_seen = excluded.last_seen",
                [(r["url"], r["host"], source, ts, ts) for r in rows],
            )
        return len(rows)

    def upsert_phishing_domains(self, domains: list[str], source: str) -> int:
        ts = now_iso()
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO phishing_domains (domain, tld, source, first_seen, last_seen) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(domain) DO UPDATE SET last_seen = excluded.last_seen",
                [(d, d.rsplit(".", 1)[-1], source, ts, ts) for d in domains],
            )
        return len(domains)

    def replace_legit_domains(self, rows: list[dict], source: str) -> int:
        with self._connect() as conn:
            conn.execute("DELETE FROM legit_domains")
            conn.executemany(
                "INSERT OR IGNORE INTO legit_domains (domain, label, tld, rank, source) "
                "VALUES (?, ?, ?, ?, ?)",
                [(r["domain"], r["label"], r["tld"], r["rank"], source) for r in rows],
            )
        return len(rows)

    def replace_tlds(self, tlds: list[str]) -> int:
        with self._connect() as conn:
            conn.execute("DELETE FROM tlds")
            conn.executemany("INSERT OR IGNORE INTO tlds (tld) VALUES (?)", [(t,) for t in tlds])
        return len(tlds)

    def replace_public_suffixes(self, rows: list[tuple[str, str]]) -> int:
        with self._connect() as conn:
            conn.execute("DELETE FROM public_suffixes")
            conn.executemany(
                "INSERT OR IGNORE INTO public_suffixes (suffix, section) VALUES (?, ?)", rows
            )
        return len(rows)

    def upsert_kev(self, rows: list[dict]) -> int:
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO kev (cve_id, vendor, product, name, date_added, "
                "short_description, required_action, due_date, ransomware_use, cwes) "
                "VALUES (:cve_id, :vendor, :product, :name, :date_added, :short_description, "
                ":required_action, :due_date, :ransomware_use, :cwes)",
                rows,
            )
        return len(rows)

    def upsert_breaches(self, rows: list[dict]) -> int:
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO breaches (name, title, domain, breach_date, added_date, "
                "pwn_count, data_classes, is_verified, description) "
                "VALUES (:name, :title, :domain, :breach_date, :added_date, :pwn_count, "
                ":data_classes, :is_verified, :description)",
                rows,
            )
        return len(rows)

    def upsert_scam_reports(self, rows: list[dict], source: str) -> int:
        ts = now_iso()
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO scam_reports (link, title, published, summary, categories, "
                "source, fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(r["link"], r["title"], r["published"], r["summary"], r["categories"], source, ts)
                 for r in rows],
            )
        return len(rows)

    def log_start(self, source: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO sync_log (source, status, started_at) VALUES (?, 'running', ?)",
                (source, now_iso()),
            )
            return cur.lastrowid

    def log_finish(self, log_id: int, status: str, rows: int = 0, message: str = ""):
        with self._connect() as conn:
            conn.execute(
                "UPDATE sync_log SET status = ?, rows = ?, message = ?, finished_at = ? WHERE id = ?",
                (status, rows, message[:500], now_iso(), log_id),
            )

    # ------------------------------------------------------------------ #
    # Pembacaan (dipakai aplikasi web)
    # ------------------------------------------------------------------ #
    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def scalar(self, sql: str, params: tuple = ()):
        with self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
            return row[0] if row else None

    def counts(self) -> dict:
        tabel = ["phishing_urls", "phishing_domains", "legit_domains", "tlds",
                 "public_suffixes", "kev", "breaches", "scam_reports"]
        with self._connect() as conn:
            return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tabel}

    def is_empty(self) -> bool:
        c = self.counts()
        return c["phishing_domains"] == 0 and c["kev"] == 0 and c["breaches"] == 0

    def last_sync(self) -> list[dict]:
        """Status sinkronisasi terakhir untuk setiap sumber."""
        return self.query(
            "SELECT s.source, s.status, s.rows, s.message, s.started_at, s.finished_at "
            "FROM sync_log s JOIN (SELECT source, MAX(id) AS mid FROM sync_log GROUP BY source) m "
            "ON s.id = m.mid ORDER BY s.source"
        )

    def last_success_at(self) -> str | None:
        return self.scalar("SELECT MAX(finished_at) FROM sync_log WHERE status = 'ok'")

    def export_csv(self, table: str, path: str | Path) -> int:
        """Ekspor satu tabel ke CSV (bahan laporan & analisis lanjutan)."""
        if table not in {"phishing_urls", "phishing_domains", "kev", "breaches", "scam_reports"}:
            raise ValueError(f"Tabel '{table}' tidak boleh diekspor")
        rows = self.query(f"SELECT * FROM {table}")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            if rows:
                writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
        return len(rows)
