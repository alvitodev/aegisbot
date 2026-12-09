"""Uji unit dan integrasi untuk pipeline Threat Intelligence & Security Tools."""
import json
from unittest.mock import patch

import pytest

import scraper
from app import create_app
from chatbot.domains import is_ip, split_domain
from chatbot.intel_db import ThreatIntelDB
from chatbot.security_tools import ThreatIntelAnalyzer


# ------------------------------------------------------------------ #
# 1. Domain & PSL Utilities
# ------------------------------------------------------------------ #
def test_split_domain_icann_private_dan_ip():
    suffixes = {"co.id": "ICANN", "com": "ICANN", "workers.dev": "PRIVATE", "xyz": "ICANN"}
    p1 = split_domain("m.tokopedia.co.id", suffixes)
    assert p1["registrable"] == "tokopedia.co.id"
    assert p1["label"] == "tokopedia"
    assert p1["section"] == "ICANN"
    assert p1["subdomains"] == ["m"]

    p2 = split_domain("abc-13.zitalaisha.workers.dev", suffixes)
    assert p2["suffix"] == "workers.dev"
    assert p2["section"] == "PRIVATE"
    assert p2["registrable"] == "zitalaisha.workers.dev"

    p3 = split_domain("192.168.1.50", suffixes)
    assert is_ip(p3["host"]) is True
    assert p3["tld"] == ""


# ------------------------------------------------------------------ #
# 2. Pure Parsers in scraper.py (tanpa jaringan)
# ------------------------------------------------------------------ #
def test_parsers_scraper():
    assert len(scraper.parse_openphish("https://evil.xyz/login\n# comment\nhttps://evil.xyz/login\n")) == 1
    assert scraper.parse_domain_list("# header\n0.0.0.0 Phish.COM\n*.bad.xyz\n") == ["bad.xyz", "phish.com"]
    assert scraper.parse_iana_tlds("# Version 2026\nCOM\nID\nXYZ\n") == ["com", "id", "xyz"]

    psl = scraper.parse_public_suffix_list("// comment\nco.id\n// ===BEGIN PRIVATE DOMAINS===\nworkers.dev\n")
    assert ("co.id", "ICANN") in psl
    assert ("workers.dev", "PRIVATE") in psl

    suffixes = {"co.id": "ICANN", "com": "ICANN"}
    tranco = scraper.parse_tranco("1,google.com\n15000,kampus.ac.id\n50000,random.org\n", suffixes)
    assert [r["domain"] for r in tranco] == ["google.com", "kampus.ac.id"]

    kev_bytes = json.dumps({
        "vulnerabilities": [{
            "cveID": "CVE-2026-1001", "vendorProject": "Microsoft", "product": "Edge",
            "vulnerabilityName": "RCE", "dateAdded": "2026-12-01",
            "shortDescription": "Test desc", "requiredAction": "Apply patch",
            "dueDate": "2026-12-15", "knownRansomwareCampaignUse": "Known", "cwes": ["CWE-94"],
        }]
    }).encode()
    kev = scraper.parse_kev(kev_bytes)
    assert kev[0]["cve_id"] == "CVE-2026-1001"
    assert kev[0]["ransomware_use"] == "Known"

    hibp_bytes = json.dumps([{
        "Name": "ExampleBreach", "Title": "Example", "Domain": "Example.com",
        "BreachDate": "2024-05-01", "AddedDate": "2024-06-01T00:00:00Z",
        "PwnCount": 12345, "DataClasses": ["Email addresses", "Passwords"],
        "IsVerified": True, "Description": "<p>Test <b>HTML</b></p>",
    }]).encode()
    breaches = scraper.parse_hibp_breaches(hibp_bytes)
    assert breaches[0]["domain"] == "example.com"
    assert breaches[0]["description"] == "Test HTML"

    rss_bytes = (
        b'<?xml version="1.0"?><rss><channel><item>'
        b"<title>[SALAH] Undian Berhadiah</title>"
        b"<link>https://turnbackhoax.id/1</link>"
        b"<pubDate>Mon, 01 Dec 2026 10:00:00 +0000</pubDate>"
        b"<description>&lt;p&gt;Hoaks penipuan.&lt;/p&gt;</description>"
        b"<category>Penipuan</category>"
        b"</item></channel></rss>"
    )
    rss = scraper.parse_rss(rss_bytes)
    assert rss[0]["published"] == "2026-12-01"
    assert rss[0]["categories"] == "Penipuan"


# ------------------------------------------------------------------ #
# 3. Fixture ThreatIntelDB terisi contoh data
# ------------------------------------------------------------------ #
@pytest.fixture
def intel_db(tmp_path):
    db = ThreatIntelDB(tmp_path / "intel.db")
    db.replace_public_suffixes([
        ("com", "ICANN"), ("co.id", "ICANN"), ("xyz", "ICANN"), ("workers.dev", "PRIVATE"),
    ])
    db.replace_tlds(["com", "id", "xyz", "dev"])
    db.replace_legit_domains([
        {"domain": "google.com", "label": "google", "tld": "com", "rank": 1},
        {"domain": "bca.co.id", "label": "bca", "tld": "id", "rank": 500},
        {"domain": "tokopedia.com", "label": "tokopedia", "tld": "com", "rank": 350},
        {"domain": "facebook.com", "label": "facebook", "tld": "com", "rank": 4},
    ], "tranco:test")
    db.upsert_phishing_urls(
        [{"url": "https://evil-login.xyz/bank", "host": "evil-login.xyz"}],
        "openphish",
    )
    db.upsert_phishing_domains(["evil-login.xyz", "scam-site.xyz"] + [f"p{i}.xyz" for i in range(210)], "phishing_army")
    db.upsert_kev([{
        "cve_id": "CVE-2026-9999", "vendor": "Apache", "product": "HTTP Server",
        "name": "Path Traversal", "date_added": "2026-12-08",
        "short_description": "Test vuln", "required_action": "Upgrade",
        "due_date": "2026-12-22", "ransomware_use": "Known", "cwes": "CWE-22",
    }])
    db.upsert_breaches([{
        "name": "TokoTest", "title": "TokoTest Breach", "domain": "tokotest.id",
        "breach_date": "2023-04-01", "added_date": "2023-05-01",
        "pwn_count": 900000, "data_classes": "Emails, Passwords",
        "is_verified": 1, "description": "Sample breach",
    }])
    db.upsert_scam_reports([{
        "link": "https://turnbackhoax.id/2026/12/scam-apk",
        "title": "[SALAH] File APK Resi Kurir Resmi",
        "published": "2026-12-07",
        "summary": "Modus penipuan APK kurir di WhatsApp.",
        "categories": "Penipuan",
    }], "turnbackhoax")
    return db


def test_intel_db_counts_dan_ekspor_csv(intel_db, tmp_path):
    c = intel_db.counts()
    assert c["phishing_urls"] == 1
    assert c["kev"] == 1
    assert c["breaches"] == 1
    assert c["scam_reports"] == 1
    csv_file = tmp_path / "kev.csv"
    assert intel_db.export_csv("kev", csv_file) == 1
    assert "CVE-2026-9999" in csv_file.read_text(encoding="utf-8")


def test_analyzer_url_deteksi_phishing_typo_dan_sah(intel_db):
    az = ThreatIntelAnalyzer(intel_db)

    r_hit = az.analyze_url("https://evil-login.xyz/bank")
    assert r_hit["risk_score"] == 100
    assert r_hit["level"] == "BERBAHAYA"

    r_typo = az.analyze_url("https://tokoped1a.com/login")
    assert r_typo["risk_score"] >= 30
    assert any("typosquatting" in s.lower() for s in r_typo["signals"])

    r_priv = az.analyze_url("http://facebook-verify.workers.dev")
    assert r_priv["risk_score"] >= 70
    assert r_priv["level"] == "BERBAHAYA"

    r_ip = az.analyze_url("http://192.168.10.5/login")
    assert r_ip["risk_score"] >= 60

    r_ok = az.analyze_url("https://tokopedia.com")
    assert r_ok["level"] == "AMAN"
    assert r_ok["tranco_rank"] == 350


def test_analyzer_password_entropi_dan_hibp_mock(intel_db):
    az = ThreatIntelAnalyzer(intel_db)
    # 123456 -> SHA1 7C4A8D09CA3762AF61E59520943DC26494F8941B (suffix after 5 chars)
    fake_body = "D09CA3762AF61E59520943DC26494F8941B:99999\n00000000000000000000000000000000000:1\n"

    class FakeResp:
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self):
            return fake_body.encode()

    with patch("urllib.request.urlopen", return_value=FakeResp()):
        res_bad = az.analyze_password("123456")
        assert res_bad["breach_count"] == 99999
        assert res_bad["level"] == "BOCOR (TIDAK AMAN)"
        assert "123456" not in res_bad["reply"]

        res_good = az.analyze_password("Kuda!Menari#Kopi99$Segar")
        assert res_good["breach_count"] == 0
        assert res_good["nist_single_factor_ok"] is True
        assert res_good["level"] == "KUAT"
        assert "Kuda!Menari" not in res_good["reply"]


def test_analyzer_lookup_dan_routing(intel_db):
    az = ThreatIntelAnalyzer(intel_db)
    assert "CVE-2026-9999" in az.search_kev("CVE terbaru")["reply"]
    assert "TokoTest Breach" in az.search_breaches("breach terbesar")["reply"]
    assert "APK Resi Kurir" in az.search_scam_reports("penipuan terbaru")["reply"]

    # Routing tidak boleh mencegat pertanyaan Q&A standar
    assert az.handle_chat("cek email bocor") is None
    assert az.handle_chat("cara bikin password kuat") is None
    assert az.handle_chat("ciri link phishing") is None

    # Routing harus menangkap perintah alat nyata
    pw_route = az.handle_chat("cek password rahasiaku123")
    assert pw_route["intent"] == "tool:password_check"
    assert pw_route["redacted_message"] == "cek password [DIRAHASIAKAN]"
    assert "rahasiaku123" not in pw_route["reply"]

    assert az.handle_chat("https://evil-login.xyz/bank")["intent"] == "tool:url_check"
    assert az.handle_chat("CVE-2026-9999")["intent"] == "tool:cve_lookup"
    assert az.handle_chat("kebocoran terbesar")["intent"] == "tool:breach_lookup"
    assert az.handle_chat("penipuan terbaru")["intent"] == "tool:scam_feed"


# ------------------------------------------------------------------ #
# 4. Integrasi Flask API Intelijen & Ekspor CSV
# ------------------------------------------------------------------ #
def test_flask_intel_endpoints_dan_redaksi_password(tmp_path):
    intel_path = tmp_path / "intel.db"
    db = ThreatIntelDB(intel_path)
    db.replace_tlds(["com", "xyz"])
    db.upsert_kev([{
        "cve_id": "CVE-2026-5555", "vendor": "Google", "product": "Chrome",
        "name": "Heap Overflow", "date_added": "2026-12-09",
        "short_description": "Test", "required_action": "Update Chrome",
        "due_date": "2026-12-23", "ransomware_use": "Unknown", "cwes": "CWE-122",
    }])
    db.upsert_phishing_domains(["phish-demo.xyz"], "phishing_army")

    app = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "chat.db"),
        "INTEL_DB": str(intel_path),
    })
    c = app.test_client()

    assert c.get("/api/intel/status").get_json()["counts"]["kev"] == 1
    assert c.get("/api/intel/kev?q=Chrome").get_json()["items"][0]["cve_id"] == "CVE-2026-5555"

    url_res = c.post("/api/intel/check-url", json={"url": "https://phish-demo.xyz/login"})
    assert url_res.status_code == 200
    assert url_res.get_json()["level"] == "BERBAHAYA"

    with patch("chatbot.security_tools.ThreatIntelAnalyzer._check_hibp_pwned", return_value=(0, True)):
        chat_pw = c.post("/api/chat", json={"message": "cek password RahasiaSuperPanjang!99", "theme": "aegis"})
        assert chat_pw.status_code == 200
        assert chat_pw.get_json()["intent"] == "tool:password_check"

    hist = c.get("/api/history/aegis").get_json()
    assert hist[0]["text"] == "cek password [DIRAHASIAKAN]"
    assert all("RahasiaSuperPanjang" not in h["text"] for h in hist)

    csv_hist = c.get("/api/export/history/aegis")
    assert csv_hist.status_code == 200
    assert "text/csv" in csv_hist.content_type
    assert "DIRAHASIAKAN" in csv_hist.get_data(as_text=True)

    csv_kev = c.get("/api/export/intel/kev")
    assert csv_kev.status_code == 200
    assert "CVE-2026-5555" in csv_kev.get_data(as_text=True)
    assert c.get("/api/export/intel/tidak-ada").status_code == 404


def test_halaman_intel_explorer(tmp_path):
    intel_path = tmp_path / "intel.db"
    ThreatIntelDB(intel_path)
    app = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "chat.db"),
        "INTEL_DB": str(intel_path),
    })
    res = app.test_client().get("/intel")
    assert res.status_code == 200
    assert "Threat Explorer" in res.get_data(as_text=True)
