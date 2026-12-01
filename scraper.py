"""
Perayap (scraper) data intelijen ancaman siber untuk AegisBot.

Mengambil data NYATA dari sumber publik, menyimpannya ke SQLite
(`data/threat_intel.db`), lalu (opsional) mengekspor ke CSV.

    Sumber                         Isi                                     Format
    -----------------------------  --------------------------------------  ------
    OpenPhish Community Feed       URL phishing aktif                      TXT
    Phishing Army Blocklist        Domain phishing (agregasi PhishTank,    TXT
                                   OpenPhish, CERT.PL, urlscan.io, dst.)
    Tranco Top Sites               Peringkat domain sah (acuan typosquat)  CSV
    IANA Root Zone                 Daftar TLD resmi                        TXT
    Mozilla Public Suffix List     Akhiran publik & platform hosting       TXT
    CISA KEV Catalog               Celah keamanan yang sedang dieksploitasi JSON
    Have I Been Pwned              Katalog insiden kebocoran data          JSON
    TurnBackHoax.id (Mafindo)      Laporan hoaks & penipuan di Indonesia   RSS

Jalankan:
    python scraper.py                       # semua sumber
    python scraper.py --sources kev hibp    # sebagian sumber
    python scraper.py --export              # sekaligus ekspor CSV ke data/exports/
"""
import argparse
import csv
import html
import io
import json
import logging
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

from chatbot.domains import host_from_url, split_domain
from chatbot.intel_db import ThreatIntelDB

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "threat_intel.db"
EXPORT_DIR = DATA_DIR / "exports"

USER_AGENT = "AegisBot-ThreatIntel/1.0 (+https://github.com/alvitodev/aegisbot; academic project)"
POLITE_DELAY = 1.5          # jeda antar-permintaan agar tidak membebani server sumber
TIMEOUT = 60

URLS = {
    "openphish": "https://openphish.com/feed.txt",
    "phishing_army": "https://phishing.army/download/phishing_army_blocklist.txt",
    "tranco_latest": "https://tranco-list.eu/api/lists/date/latest",
    "iana_tld": "https://data.iana.org/TLD/tlds-alpha-by-domain.txt",
    "public_suffix": "https://publicsuffix.org/list/public_suffix_list.dat",
    "cisa_kev": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
    "hibp_breaches": "https://haveibeenpwned.com/api/v3/breaches",
    "turnbackhoax": "https://turnbackhoax.id/feed/",
}

TRANCO_TOP_N = 100_000      # diunduh; disimpan: 10.000 teratas global + seluruh domain .id
TRANCO_KEEP_GLOBAL = 10_000
TURNBACKHOAX_PAGES = 5

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger("AegisScraper")


# ---------------------------------------------------------------------- #
# HTTP
# ---------------------------------------------------------------------- #
def fetch(url: str, retries: int = 2) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_err = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return resp.read()
        except Exception as err:  # noqa: BLE001 - dicatat lalu dicoba ulang
            last_err = err
            logger.warning(f"Gagal mengambil {url} (percobaan {attempt + 1}): {err}")
            time.sleep(POLITE_DELAY * (attempt + 1))
    raise RuntimeError(f"Tidak bisa mengambil {url}: {last_err}")


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return " ".join(html.unescape(text).split())


# ---------------------------------------------------------------------- #
# Parser (fungsi murni, diuji di tests/test_intel.py)
# ---------------------------------------------------------------------- #
def parse_openphish(raw: str) -> list[dict]:
    rows, seen = [], set()
    for line in raw.splitlines():
        url = line.strip()
        if not url or url.startswith("#") or url in seen:
            continue
        host = host_from_url(url)
        if host:
            seen.add(url)
            rows.append({"url": url, "host": host})
    return rows


def parse_domain_list(raw: str) -> list[str]:
    domains = set()
    for line in raw.splitlines():
        line = line.strip().lower()
        if not line or line.startswith("#"):
            continue
        d = line.split()[-1].lstrip("*.").rstrip(".")
        if "." in d and re.fullmatch(r"[a-z0-9.-]+", d):
            domains.add(d)
    return sorted(domains)


def parse_iana_tlds(raw: str) -> list[str]:
    return [l.strip().lower() for l in raw.splitlines() if l.strip() and not l.startswith("#")]


def parse_public_suffix_list(raw: str) -> list[tuple[str, str]]:
    rows, section = [], "ICANN"
    for line in raw.splitlines():
        line = line.strip()
        if "===BEGIN PRIVATE DOMAINS===" in line:
            section = "PRIVATE"
        if not line or line.startswith("//") or line.startswith("!"):
            continue
        rows.append((line.split()[0].lower(), section))
    return rows


def parse_tranco(raw: str, suffixes: dict[str, str]) -> list[dict]:
    rows = []
    for rec in csv.reader(io.StringIO(raw)):
        if len(rec) < 2 or not rec[0].isdigit():
            continue
        rank, domain = int(rec[0]), rec[1].strip().lower()
        tld = domain.rsplit(".", 1)[-1]
        if rank > TRANCO_KEEP_GLOBAL and tld != "id":
            continue
        parts = split_domain(domain, suffixes)
        rows.append({"domain": domain, "label": parts["label"], "tld": tld, "rank": rank})
    return rows


def parse_kev(raw: bytes) -> list[dict]:
    data = json.loads(raw)
    rows = []
    for v in data.get("vulnerabilities", []):
        rows.append({
            "cve_id": v.get("cveID", ""),
            "vendor": v.get("vendorProject", ""),
            "product": v.get("product", ""),
            "name": v.get("vulnerabilityName", ""),
            "date_added": v.get("dateAdded", ""),
            "short_description": v.get("shortDescription", ""),
            "required_action": v.get("requiredAction", ""),
            "due_date": v.get("dueDate", ""),
            "ransomware_use": v.get("knownRansomwareCampaignUse", ""),
            "cwes": ", ".join(v.get("cwes", []) or []),
        })
    return [r for r in rows if r["cve_id"]]


def parse_hibp_breaches(raw: bytes) -> list[dict]:
    rows = []
    for b in json.loads(raw):
        rows.append({
            "name": b.get("Name", ""),
            "title": b.get("Title", ""),
            "domain": (b.get("Domain") or "").lower(),
            "breach_date": b.get("BreachDate", ""),
            "added_date": (b.get("AddedDate") or "")[:10],
            "pwn_count": int(b.get("PwnCount") or 0),
            "data_classes": ", ".join(b.get("DataClasses", []) or []),
            "is_verified": 1 if b.get("IsVerified") else 0,
            "description": strip_html(b.get("Description", ""))[:1200],
        })
    return [r for r in rows if r["name"]]


def parse_rss(raw: bytes) -> list[dict]:
    rows = []
    root = ET.fromstring(raw)
    for item in root.iter("item"):
        title = strip_html(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        pub = item.findtext("pubDate") or ""
        try:
            published = parsedate_to_datetime(pub).date().isoformat()
        except (TypeError, ValueError):
            published = ""
        cats = [strip_html(c.text or "") for c in item.findall("category")]
        rows.append({
            "link": link,
            "title": title,
            "published": published,
            "summary": strip_html(item.findtext("description") or "")[:600],
            "categories": ", ".join(c for c in cats if c),
        })
    return rows


# ---------------------------------------------------------------------- #
# Tahapan sinkronisasi per sumber
# ---------------------------------------------------------------------- #
def load_suffixes(db: ThreatIntelDB) -> dict[str, str]:
    return {r["suffix"]: r["section"] for r in db.query("SELECT suffix, section FROM public_suffixes")}


def sync_public_suffix(db):
    return db.replace_public_suffixes(parse_public_suffix_list(fetch(URLS["public_suffix"]).decode("utf-8")))


def sync_iana(db):
    return db.replace_tlds(parse_iana_tlds(fetch(URLS["iana_tld"]).decode("utf-8")))


def sync_tranco(db):
    meta = json.loads(fetch(URLS["tranco_latest"]))
    time.sleep(POLITE_DELAY)
    raw = fetch(f"https://tranco-list.eu/download/{meta['list_id']}/{TRANCO_TOP_N}").decode("utf-8")
    return db.replace_legit_domains(parse_tranco(raw, load_suffixes(db)), f"tranco:{meta['list_id']}")


def sync_openphish(db):
    rows = parse_openphish(fetch(URLS["openphish"]).decode("utf-8", "replace"))
    db.upsert_phishing_urls(rows, "openphish")
    db.upsert_phishing_domains(sorted({r["host"] for r in rows if "." in r["host"]}), "openphish")
    return len(rows)


def sync_phishing_army(db):
    domains = parse_domain_list(fetch(URLS["phishing_army"]).decode("utf-8", "replace"))
    return db.upsert_phishing_domains(domains, "phishing_army")


def sync_kev(db):
    return db.upsert_kev(parse_kev(fetch(URLS["cisa_kev"])))


def sync_hibp(db):
    return db.upsert_breaches(parse_hibp_breaches(fetch(URLS["hibp_breaches"])))


def sync_turnbackhoax(db):
    total = 0
    for page in range(1, TURNBACKHOAX_PAGES + 1):
        url = URLS["turnbackhoax"] + (f"?paged={page}" if page > 1 else "")
        try:
            rows = parse_rss(fetch(url, retries=1))
        except Exception as err:  # noqa: BLE001 - halaman lama bisa tidak tersedia
            logger.warning(f"Halaman RSS {page} dilewati: {err}")
            break
        total += db.upsert_scam_reports(rows, "turnbackhoax")
        time.sleep(POLITE_DELAY)
    return total


# Urutan penting: PSL lebih dulu karena dipakai saat memproses Tranco
TAHAPAN = {
    "psl": ("public_suffix", sync_public_suffix),
    "iana": ("iana_tld", sync_iana),
    "tranco": ("tranco", sync_tranco),
    "openphish": ("openphish", sync_openphish),
    "phishing_army": ("phishing_army", sync_phishing_army),
    "kev": ("cisa_kev", sync_kev),
    "hibp": ("hibp_breaches", sync_hibp),
    "turnbackhoax": ("turnbackhoax", sync_turnbackhoax),
}


def run_sync(db_path: str | Path = DB_PATH, sources: list[str] | None = None) -> list[dict]:
    db = ThreatIntelDB(db_path)
    hasil = []
    for key in sources or list(TAHAPAN):
        source_name, func = TAHAPAN[key]
        log_id = db.log_start(source_name)
        started = time.time()
        try:
            rows = func(db)
            db.log_finish(log_id, "ok", rows, f"{rows} baris dalam {time.time() - started:.1f} dtk")
            logger.info(f"[OK] {source_name}: {rows} baris")
            hasil.append({"source": source_name, "status": "ok", "rows": rows})
        except Exception as err:  # noqa: BLE001 - satu sumber gagal tidak menghentikan yang lain
            db.log_finish(log_id, "error", 0, str(err))
            logger.error(f"[GAGAL] {source_name}: {err}")
            hasil.append({"source": source_name, "status": "error", "message": str(err)})
        time.sleep(POLITE_DELAY)
    return hasil


def export_all(db_path: str | Path = DB_PATH, out_dir: Path = EXPORT_DIR):
    db = ThreatIntelDB(db_path)
    for table in ["phishing_urls", "phishing_domains", "kev", "breaches", "scam_reports"]:
        n = db.export_csv(table, out_dir / f"{table}.csv")
        logger.info(f"Ekspor {table}.csv: {n} baris")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Perayap data intelijen ancaman AegisBot")
    parser.add_argument("--sources", nargs="*", choices=list(TAHAPAN), help="sumber yang diambil")
    parser.add_argument("--db", default=str(DB_PATH), help="lokasi database SQLite")
    parser.add_argument("--export", action="store_true", help="ekspor tabel ke CSV setelah sinkron")
    args = parser.parse_args(argv)

    hasil = run_sync(args.db, args.sources)
    if args.export:
        export_all(args.db)
    gagal = [h for h in hasil if h["status"] != "ok"]
    print(f"\nSelesai: {len(hasil) - len(gagal)} sumber berhasil, {len(gagal)} gagal.")
    return 1 if gagal and len(gagal) == len(hasil) else 0


if __name__ == "__main__":
    sys.exit(main())
