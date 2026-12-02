"""Alat analisis keamanan siber berbasis data intelijen nyata (`ThreatIntelDB`).

Modul ini tidak mengarang jawaban statis: seluruh pengecekan URL phishing,
typosquatting terhadap Tranco Top Sites, pencarian CISA KEV, katalog kebocoran
Have I Been Pwned, dan laporan hoaks/penipuan TurnBackHoax membaca langsung
dari database SQLite yang diisi oleh `scraper.py` (serta HIBP k-anonymity API
untuk pengecekan kata sandi tanpa mengirim sandi asli).
"""
import hashlib
import math
import re
import urllib.request
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from .domains import host_from_url, is_ip, split_domain
from .intel_db import ThreatIntelDB

URL_RE = re.compile(r"(https?://[^\s<>\"']+)", re.IGNORECASE)
CVE_RE = re.compile(r"\b(CVE-\d{4}-\d{4,})\b", re.IGNORECASE)
PASSWORD_CMD_RE = re.compile(
    r"^(?:cek|uji|tes|periksa)\s+(?:password|pass|pw|sandi)\s+(.+)$",
    re.IGNORECASE,
)
DOMAIN_CMD_RE = re.compile(
    r"^(?:cek|scan|periksa|analisis)\s+(?:link|url|situs|domain|web|website)\s+(\S+)",
    re.IGNORECASE,
)

SUSPICIOUS_KEYWORDS = (
    "login", "verify", "signin", "account", "secure",
    "update", "hadiah", "klaim", "blokir", "undangan",
)

HIBP_RANGE_URL = "https://api.pwnedpasswords.com/range/{prefix}"
USER_AGENT = "AegisBot-ThreatIntel/1.0 (+https://github.com/alvitodev/aegisbot; academic project)"


def _format_crack_time(entropy_bits: float) -> str:
    """Estimasi waktu brute-force offline (asumsi 10^10 tebakan/detik)."""
    if entropy_bits <= 0:
        return "instan"
    if entropy_bits > 95:
        return "jutaan abad"
    seconds = (2.0 ** entropy_bits) / 1e10
    if seconds < 1:
        return "< 1 detik (instan)"
    if seconds < 60:
        return f"~{int(seconds)} detik"
    minutes = seconds / 60
    if minutes < 60:
        return f"~{int(minutes)} menit"
    hours = minutes / 60
    if hours < 24:
        return f"~{int(hours)} jam"
    days = hours / 24
    if days < 365:
        return f"~{int(days)} hari"
    years = days / 365.25
    if years < 100:
        return f"~{int(years)} tahun"
    centuries = years / 100
    if centuries < 10_000:
        return f"~{int(centuries):,} abad".replace(",", ".")
    return "jutaan abad"


def _has_weak_sequence(pw: str) -> bool:
    """Deteksi pengulangan karakter (>=3x) atau urutan keyboard/angka sederhana."""
    lower = pw.lower()
    if re.search(r"(.)\1\1", lower):
        return True
    sequences = ("0123456789", "abcdefghijklmnopqrstuvwxyz", "qwertyuiop", "asdfghjkl", "zxcvbnm")
    for seq in sequences:
        for i in range(len(seq) - 3):
            sub = seq[i : i + 4]
            if sub in lower or sub[::-1] in lower:
                return True
    return False


class ThreatIntelAnalyzer:
    """Penganalisis keamanan siber berbasis data nyata di `ThreatIntelDB`."""

    def __init__(self, db: ThreatIntelDB):
        self.db = db
        self._loaded = False
        self._suffixes: dict[str, str] = {}
        self._tlds: set[str] = set()
        self._legit_by_domain: dict[str, int] = {}
        self._legit_labels: list[tuple[str, str, int]] = []

    def refresh_cache(self):
        """Muat ulang cache PSL, TLD, dan Tranco dari SQLite."""
        self._suffixes = {
            r["suffix"]: r["section"]
            for r in self.db.query("SELECT suffix, section FROM public_suffixes")
        }
        self._tlds = {r["tld"] for r in self.db.query("SELECT tld FROM tlds")}
        legit_rows = self.db.query(
            "SELECT domain, label, rank FROM legit_domains ORDER BY rank ASC"
        )
        self._legit_by_domain = {r["domain"]: r["rank"] for r in legit_rows}
        self._legit_labels = [
            (r["label"], r["domain"], r["rank"])
            for r in legit_rows
            if len(r["label"]) >= 4
        ]
        self._loaded = True

    def _ensure_cache(self):
        if not self._loaded:
            self.refresh_cache()

    # ------------------------------------------------------------------ #
    # 1. URL / Domain Phishing Analyzer
    # ------------------------------------------------------------------ #
    def analyze_url(self, raw_url: str) -> dict:
        self._ensure_cache()
        cleaned = (raw_url or "").strip().rstrip(".,);!?'\"")
        if not cleaned:
            return {
                "url": "", "host": "", "registrable": "", "risk_score": 0,
                "level": "TIDAK VALID", "tranco_rank": None,
                "phishing_hits": [], "signals": ["URL kosong."],
                "reply": "URL tidak boleh kosong. Contoh: cek link https://contoh-domain.xyz",
            }

        has_http = cleaned.lower().startswith("http://")
        normalized_url = cleaned if "://" in cleaned else f"https://{cleaned}"
        host = host_from_url(normalized_url)
        parts = split_domain(host, self._suffixes)
        registrable = parts["registrable"]
        label = parts["label"]
        tld = parts["tld"]

        if not host:
            return {
                "url": cleaned, "host": "", "registrable": "", "risk_score": 0,
                "level": "TIDAK VALID", "tranco_rank": None,
                "phishing_hits": [], "signals": ["Format URL tidak dikenali."],
                "reply": f"Format tautan '{cleaned}' tidak valid.",
            }

        risk = 0
        phishing_hits: list[dict] = []
        signals: list[str] = []

        # Cek kecocokan URL persis & host di OpenPhish
        cand_urls = {normalized_url.lower(), normalized_url.lower().rstrip("/")}
        url_rows = self.db.query(
            "SELECT url, host, source, last_seen FROM phishing_urls "
            "WHERE lower(rtrim(url, '/')) IN (?, ?) OR host = ? LIMIT 5",
            (normalized_url.lower().rstrip("/"), normalized_url.lower(), host),
        )
        for r in url_rows:
            is_exact = r["url"].lower().rstrip("/") in cand_urls
            phishing_hits.append({"match": "url" if is_exact else "host", "source": r["source"], "value": r["url"]})
        if any(h["match"] == "url" for h in phishing_hits):
            risk = 100
            signals.append("Tautan persis terdaftar di feed phishing aktif (OpenPhish).")
        elif phishing_hits:
            risk = max(risk, 95)
            signals.append(f"Host '{host}' terdaftar di feed phishing aktif (OpenPhish).")

        # Cek domain di Phishing Army / OpenPhish
        dom_rows = self.db.query(
            "SELECT domain, source, last_seen FROM phishing_domains WHERE domain IN (?, ?) LIMIT 5",
            (host, registrable),
        )
        for r in dom_rows:
            phishing_hits.append({"match": "domain", "source": r["source"], "value": r["domain"]})
            risk = max(risk, 95)
            signals.append(f"Domain '{r['domain']}' masuk daftar hitam {r['source']}.")

        # Cek reputasi domain sah di Tranco Top Sites
        tranco_rank = self._legit_by_domain.get(registrable) or self._legit_by_domain.get(host)
        if tranco_rank is not None and not phishing_hits:
            signals.append(f"Domain terdaftar di Tranco Top Sites (peringkat #{tranco_rank:,}).")

        # Sinyal struktural & statistik dari database
        if is_ip(host):
            risk += 40
            signals.append("Menggunakan alamat IP mentah tanpa nama domain resmi.")

        if has_http:
            risk += 15
            signals.append("Menggunakan protokol HTTP tanpa enkripsi TLS/HTTPS.")

        if parts["section"] == "PRIVATE":
            risk += 20
            signals.append(
                f"Berada di platform hosting/subdomain gratis '{parts['suffix']}' (PSL PRIVATE) yang sering disalahgunakan."
            )

        # Statistik TLD dari phishing_domains di DB
        if tld and tranco_rank is None:
            tld_count = self.db.scalar("SELECT COUNT(*) FROM phishing_domains WHERE tld = ?", (tld,)) or 0
            total_phish = self.db.scalar("SELECT COUNT(*) FROM phishing_domains") or 0
            if total_phish > 0 and (tld_count >= 200 or (tld_count / total_phish) >= 0.02):
                risk += 15
                signals.append(
                    f"Ekstensi .{tld} tercatat pada {tld_count:,} domain di blocklist phishing saat ini."
                )

        # Cek IANA TLD
        if self._tlds and tld and not is_ip(host) and tld not in self._tlds:
            risk += 25
            signals.append(f"TLD '.{tld}' tidak terdaftar pada daftar resmi IANA Root Zone.")

        # Deteksi Typosquatting / Impersonasi merek terhadap Tranco Top Sites
        if tranco_rank is None and not is_ip(host) and self._legit_labels:
            impersonated = self._detect_brand_impersonation(label, parts["subdomains"])
            if impersonated:
                imp_dom, imp_rank, mode = impersonated
                if mode == "brand_token":
                    risk += 35
                    signals.append(
                        f"Terindikasi meniru merek domain populer '{imp_dom}' (Tranco #{imp_rank:,}) di subdomain/nama domain."
                    )
                else:
                    risk += 30
                    signals.append(
                        f"Nama domain '{label}' sangat mirip (typosquatting) dengan '{imp_dom}' (Tranco #{imp_rank:,})."
                    )

        # Kata kunci pancingan pada URL/host jika bukan domain populer
        if tranco_rank is None:
            lower_target = normalized_url.lower()
            matched_kw = [kw for kw in SUSPICIOUS_KEYWORDS if kw in lower_target]
            if matched_kw:
                risk += 10
                signals.append(f"Mengandung kata kunci pancingan kredensial: {', '.join(matched_kw[:4])}.")

        risk = min(100, max(0, risk))
        if risk >= 70:
            level = "BERBAHAYA"
        elif risk >= 30:
            level = "WASPADA"
        else:
            level = "AMAN"

        empty_note = ""
        if self.db.is_empty():
            empty_note = "\nCatatan: Basis data threat intel lokal masih kosong. Jalankan `python scraper.py` untuk menyinkronkan feed nyata."

        lines = [
            f"Hasil Analisis Tautan: {level} (Skor Risiko: {risk}/100)",
            f"Host: {host}" + (f" | Domain utama: {registrable}" if registrable != host else ""),
        ]
        if signals:
            lines.append("Temuan:")
            lines.extend(f"- {s}" for s in signals)
        else:
            lines.append("- Tidak ditemukan kecocokan pada daftar phishing lokal maupun anomali struktural.")
        if level == "BERBAHAYA":
            lines.append("Saran: JANGAN buka tautan ini dan jangan masukkan kata sandi atau OTP apa pun.")
        elif level == "WASPADA":
            lines.append("Saran: Verifikasi keaslian domain secara manual sebelum login atau mengisi data pribadi.")
        else:
            lines.append("Saran: Tetap periksa ulang nama domain di address bar sebelum bertransaksi.")

        return {
            "url": cleaned,
            "host": host,
            "registrable": registrable,
            "risk_score": risk,
            "level": level,
            "tranco_rank": tranco_rank,
            "phishing_hits": phishing_hits,
            "signals": signals,
            "reply": "\n".join(lines) + empty_note,
        }

    def _detect_brand_impersonation(self, label: str, subdomains: list[str]) -> tuple[str, int, str] | None:
        sub_text = ".".join(subdomains).lower()
        label_tokens = set(re.split(r"[-_0-9]+", label.lower())) - {""}

        # 1. Impersonasi merek populer (rank <= 2000 atau domain .id) pada subdomain / token tanda hubung
        for cand_label, cand_dom, cand_rank in self._legit_labels:
            if cand_rank <= 2000 or cand_dom.endswith(".id"):
                if cand_label in sub_text or (cand_label in label_tokens and cand_label != label):
                    return cand_dom, cand_rank, "brand_token"
                if len(cand_label) >= 5 and cand_label != label and cand_label in label:
                    return cand_dom, cand_rank, "brand_token"

        # 2. Kemiripan karakter (typosquatting) terhadap label Tranco panjang >= 5
        if len(label) >= 5:
            best: tuple[float, str, int] | None = None
            for cand_label, cand_dom, cand_rank in self._legit_labels:
                if len(cand_label) < 5 or cand_label == label:
                    continue
                if abs(len(cand_label) - len(label)) > 2:
                    continue
                ratio = SequenceMatcher(None, label, cand_label).ratio()
                if ratio >= 0.82 and (best is None or ratio > best[0]):
                    best = (ratio, cand_dom, cand_rank)
            if best:
                return best[1], best[2], "typo"
        return None

    # ------------------------------------------------------------------ #
    # 2. Password Strength, Entropy & HIBP k-Anonymity Checker
    # ------------------------------------------------------------------ #
    def analyze_password(
        self, password: str, check_hibp: bool = True, hibp_timeout: float = 5.0
    ) -> dict:
        if not password:
            return {
                "length": 0, "entropy_bits": 0.0, "crack_time": "instan",
                "breach_count": None, "hibp_checked": False,
                "nist_single_factor_ok": False, "level": "LEMAH",
                "advice": ["Masukkan kata sandi setelah perintah 'cek password'."],
                "reply": "Kata sandi kosong. Contoh: cek password kuda-hujan-kopi-2026",
            }

        pool = 0
        if any(c.islower() for c in password):
            pool += 26
        if any(c.isupper() for c in password):
            pool += 26
        if any(c.isdigit() for c in password):
            pool += 10
        if any(c.isascii() and not c.isalnum() for c in password):
            pool += 32
        if any(not c.isascii() for c in password):
            pool += 64

        entropy_bits = round(len(password) * math.log2(pool), 1) if pool > 0 else 0.0
        crack_time = _format_crack_time(entropy_bits)
        nist_ok = len(password) >= 15
        weak_seq = _has_weak_sequence(password)

        breach_count: int | None = None
        hibp_checked = False
        if check_hibp:
            breach_count, hibp_checked = self._check_hibp_pwned(password, timeout=hibp_timeout)

        if breach_count is not None and breach_count > 0:
            level = "BOCOR (TIDAK AMAN)"
        elif len(password) < 8 or entropy_bits < 40 or weak_seq:
            level = "LEMAH"
        elif len(password) < 15 or entropy_bits < 65:
            level = "SEDANG"
        else:
            level = "KUAT"

        advice: list[str] = []
        if breach_count is not None and breach_count > 0:
            advice.append(
                f"PERINGATAN: Kata sandi ini ditemukan {breach_count:,} kali dalam basis data kebocoran Have I Been Pwned! Segera ganti dan jangan pakai di akun mana pun."
            )
        elif hibp_checked:
            advice.append("Tidak ditemukan pada database kebocoran kata sandi Have I Been Pwned (k-anonymity).")
        elif check_hibp:
            advice.append("Pemeriksaan kebocoran online HIBP sedang tidak dapat diakses; evaluasi dihitung secara lokal.")

        if not nist_ok:
            advice.append("Standar NIST SP 800-63B Rev. 4 menyarankan minimal 15 karakter untuk faktor tunggal (atau >= 8 karakter jika disertai 2FA).")
        else:
            advice.append("Panjang memenuhi rekomendasi NIST SP 800-63B Rev. 4 (>= 15 karakter).")

        if weak_seq:
            advice.append("Terdeteksi pola berurutan atau pengulangan karakter (misal '1234', 'qwerty', 'aaa') yang mudah ditebak.")

        hibp_label = (
            f"{breach_count:,} kali bocor"
            if hibp_checked and breach_count is not None
            else ("tidak dicek" if not check_hibp else "offline/gagal")
        )
        lines = [
            f"Audit Kata Sandi (Sandi disensor demi privasi): {level}",
            f"- Panjang: {len(password)} karakter | Entropi: {entropy_bits} bit",
            f"- Estimasi brute-force offline (10^10 tebakan/dtk): {crack_time}",
            f"- Status HIBP Pwned Passwords: {hibp_label}",
            "Catatan:",
            *[f"- {a}" for a in advice],
        ]
        return {
            "length": len(password),
            "entropy_bits": entropy_bits,
            "crack_time": crack_time,
            "breach_count": breach_count,
            "hibp_checked": hibp_checked,
            "nist_single_factor_ok": nist_ok,
            "level": level,
            "advice": advice,
            "reply": "\n".join(lines),
        }

    def _check_hibp_pwned(self, password: str, timeout: float = 5.0) -> tuple[int | None, bool]:
        """Cek kebocoran sandi via HIBP k-anonymity (hanya kirim 5 char SHA-1)."""
        sha1 = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
        prefix, suffix = sha1[:5], sha1[5:]
        req = urllib.request.Request(
            HIBP_RANGE_URL.format(prefix=prefix),
            headers={"User-Agent": USER_AGENT, "Add-Padding": "true"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
            for line in body.splitlines():
                if ":" not in line:
                    continue
                h_suf, count_str = line.strip().split(":", 1)
                if h_suf.upper() == suffix:
                    return int(count_str), True
            return 0, True
        except Exception:  # noqa: BLE001 - jaringan offline tidak menggagalkan audit lokal
            return None, False

    # ------------------------------------------------------------------ #
    # 3. CISA KEV (CVE) Lookup
    # ------------------------------------------------------------------ #
    def search_kev(self, query: str = "", limit: int = 5) -> dict:
        total = self.db.scalar("SELECT COUNT(*) FROM kev") or 0
        if total == 0:
            return {
                "total": 0, "items": [],
                "reply": "Data CISA KEV belum tersedia di database lokal. Jalankan `python scraper.py --sources kev` terlebih dahulu.",
            }

        cve_match = CVE_RE.search(query or "")
        if cve_match:
            cve_id = cve_match.group(1).upper()
            rows = self.db.query("SELECT * FROM kev WHERE upper(cve_id) = ? LIMIT ?", (cve_id, limit))
        else:
            kw = self._extract_keywords(
                query,
                {"cek", "cari", "daftar", "lihat", "info", "cve", "kev", "cisa",
                 "kerentanan", "celah", "keamanan", "terbaru", "yang", "apa", "ada"},
            )
            if kw:
                like = f"%{kw}%"
                rows = self.db.query(
                    "SELECT * FROM kev WHERE vendor LIKE ? OR product LIKE ? OR name LIKE ? OR short_description LIKE ? "
                    "ORDER BY date_added DESC LIMIT ?",
                    (like, like, like, like, limit),
                )
            else:
                rows = self.db.query("SELECT * FROM kev ORDER BY date_added DESC LIMIT ?", (limit,))

        if not rows:
            return {
                "total": total, "items": [],
                "reply": f"Tidak ditemukan entri pada {total:,} kerentanan CISA KEV yang cocok dengan pencarianmu.",
            }

        lines = [f"Data CISA Known Exploited Vulnerabilities (Total katalog: {total:,} CVE):"]
        for r in rows:
            ransom = " [Dipakai Ransomware]" if (r.get("ransomware_use") or "").lower() == "known" else ""
            lines.append(
                f"- {r['cve_id']} ({r['vendor']} - {r['product']}, ditambahkan {r['date_added']}){ransom}: "
                f"{r['name']}. Tindakan: {r['required_action']}"
            )
        return {"total": total, "items": rows, "reply": "\n".join(lines)}

    # ------------------------------------------------------------------ #
    # 4. HIBP Breaches Catalog Lookup
    # ------------------------------------------------------------------ #
    def search_breaches(self, query: str = "", limit: int = 5) -> dict:
        total = self.db.scalar("SELECT COUNT(*) FROM breaches") or 0
        if total == 0:
            return {
                "total": 0, "items": [],
                "reply": "Katalog kebocoran HIBP belum tersedia di database lokal. Jalankan `python scraper.py --sources hibp` terlebih dahulu.",
            }

        q_lower = (query or "").lower()
        kw = self._extract_keywords(
            query,
            {"cek", "cari", "riwayat", "daftar", "info", "breach", "data",
             "kebocoran", "bocor", "terbaru", "terbesar", "insiden", "kasus"},
        )
        if "terbesar" in q_lower and not kw:
            rows = self.db.query("SELECT * FROM breaches ORDER BY pwn_count DESC LIMIT ?", (limit,))
        elif kw:
            like = f"%{kw}%"
            rows = self.db.query(
                "SELECT * FROM breaches WHERE name LIKE ? OR title LIKE ? OR domain LIKE ? "
                "ORDER BY pwn_count DESC LIMIT ?",
                (like, like, like, limit),
            )
        else:
            rows = self.db.query("SELECT * FROM breaches ORDER BY breach_date DESC LIMIT ?", (limit,))

        if not rows:
            return {
                "total": total, "items": [],
                "reply": f"Tidak ditemukan insiden di katalog HIBP ({total:,} insiden) untuk kata kunci '{kw}'.",
            }

        lines = [f"Katalog Kebocoran Data Have I Been Pwned (Total: {total:,} insiden):"]
        for r in rows:
            dom = r["domain"] or "-"
            lines.append(
                f"- {r['title']} ({dom}, {r['breach_date']}): {r['pwn_count']:,} akun terdampak. "
                f"Data bocor: {r['data_classes']}"
            )
        return {"total": total, "items": rows, "reply": "\n".join(lines)}

    # ------------------------------------------------------------------ #
    # 5. TurnBackHoax.id Scam & Hoax Feed Lookup
    # ------------------------------------------------------------------ #
    def search_scam_reports(self, query: str = "", limit: int = 5) -> dict:
        total = self.db.scalar("SELECT COUNT(*) FROM scam_reports") or 0
        if total == 0:
            return {
                "total": 0, "items": [],
                "reply": "Laporan TurnBackHoax.id belum tersedia di database lokal. Jalankan `python scraper.py --sources turnbackhoax` terlebih dahulu.",
            }

        kw = self._extract_keywords(
            query,
            {"penipuan", "scam", "hoaks", "hoax", "terbaru", "laporan",
             "cek", "cari", "modus", "turnbackhoax", "indonesia", "info"},
        )
        if kw:
            like = f"%{kw}%"
            rows = self.db.query(
                "SELECT * FROM scam_reports WHERE title LIKE ? OR summary LIKE ? OR categories LIKE ? "
                "ORDER BY published DESC LIMIT ?",
                (like, like, like, limit),
            )
        else:
            rows = self.db.query("SELECT * FROM scam_reports ORDER BY published DESC LIMIT ?", (limit,))

        if not rows:
            return {
                "total": total, "items": [],
                "reply": f"Tidak ditemukan laporan TurnBackHoax.id ({total:,} arsip) yang cocok dengan '{kw}'.",
            }

        lines = [f"Arsip Laporan Hoaks & Penipuan Indonesia — TurnBackHoax.id / Mafindo (Total: {total:,}):"]
        for r in rows:
            tgl = r["published"] or "-"
            lines.append(f"- [{tgl}] {r['title']} ({r['link']})")
        return {"total": total, "items": rows, "reply": "\n".join(lines)}

    @staticmethod
    def _extract_keywords(query: str, stop: set[str]) -> str:
        tokens = [t for t in re.findall(r"[a-z0-9.-]+", (query or "").lower()) if t not in stop]
        return " ".join(tokens).strip()

    # ------------------------------------------------------------------ #
    # Router Pesan Chat -> Alat Nyata
    # ------------------------------------------------------------------ #
    def handle_chat(self, message: str) -> dict | None:
        text = (message or "").strip()
        if not text:
            return None

        # 1. Audit Kata Sandi
        pw_match = PASSWORD_CMD_RE.match(text)
        if pw_match:
            pw = pw_match.group(1).strip()
            res = self.analyze_password(pw)
            return {
                "reply": res["reply"],
                "intent": "tool:password_check",
                "score": 1.0,
                "tool": "password_check",
                "data": res,
                "redacted_message": "cek password [DIRAHASIAKAN]",
            }

        # 2. Analisis URL / Domain Phishing
        url_match = URL_RE.search(text)
        if url_match:
            res = self.analyze_url(url_match.group(1))
            return {
                "reply": res["reply"],
                "intent": "tool:url_check",
                "score": 1.0,
                "tool": "url_check",
                "data": res,
            }

        dom_match = DOMAIN_CMD_RE.match(text)
        if dom_match:
            target = dom_match.group(1).rstrip(".,);!?'\"")
            if "." in target and not target.startswith("."):
                res = self.analyze_url(target)
                return {
                    "reply": res["reply"],
                    "intent": "tool:url_check",
                    "score": 1.0,
                    "tool": "url_check",
                    "data": res,
                }

        # 3. CISA KEV / CVE Lookup
        lower = text.lower()
        if (
            CVE_RE.search(text)
            or re.search(r"\b(?:cve|kev)\b", lower)
            or re.search(r"^(?:cek|cari|daftar|lihat)\s+(?:kerentanan|celah keamanan)\b", lower)
            or re.search(r"\b(?:kerentanan|celah keamanan)\s+terbaru\b", lower)
        ):
            res = self.search_kev(text)
            return {
                "reply": res["reply"],
                "intent": "tool:cve_lookup",
                "score": 1.0,
                "tool": "cve_lookup",
                "data": res,
            }

        # 4. HIBP Breach Catalog Lookup (hindari bentrok dengan Q&A "cek email bocor")
        if (
            re.search(r"^(?:cek|cari|riwayat|daftar|info)\s+(?:breach|data breach)\b", lower)
            or re.search(r"\b(?:breach|kebocoran)\s+(?:terbaru|terbesar)\b", lower)
            or re.search(r"^cek\s+kebocoran\s+(?!email\b|data\b)(\S+)", lower)
        ):
            res = self.search_breaches(text)
            return {
                "reply": res["reply"],
                "intent": "tool:breach_lookup",
                "score": 1.0,
                "tool": "breach_lookup",
                "data": res,
            }

        # 5. TurnBackHoax / Scam Feed Lookup
        if (
            re.search(r"\b(?:penipuan|scam|hoaks|hoax)\s+terbaru\b", lower)
            or re.search(r"^(?:cek|cari|laporan)\s+(?:hoaks|hoax)\b", lower)
            or "turnbackhoax" in lower
            or re.search(r"^laporan\s+penipuan\b", lower)
        ):
            res = self.search_scam_reports(text)
            return {
                "reply": res["reply"],
                "intent": "tool:scam_feed",
                "score": 1.0,
                "tool": "scam_feed",
                "data": res,
            }

        return None
