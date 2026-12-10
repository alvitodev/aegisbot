# 🛡️ AegisBot

A personal cybersecurity assistant and real-time threat intelligence web app built with **Python**, **Flask**, and **SQLite**.

AegisBot pairs an Indonesian-language cybersecurity Q&A engine with live security tools backed by **8 public threat intelligence feeds**—so everyday users can check suspicious links, audit passwords, look up exploited vulnerabilities, and get clear incident-response steps without hallucinations.

---

## Key Features

### 1. Assistant (`/`)
- **40 Cybersecurity Topics:** Covers passwords & 2FA/Passkeys, WhatsApp `.apk` scams, phishing links, public Wi-Fi risks, account recovery, fake QRIS fraud, malware, and 3-2-1 backups—with Indonesian slang normalization (`pw`, `pising`, `kebobol`, `wa`, `konek`).
- **Daily Topic Cards:** 4 rotating starter topics updated daily, plus a manual topic shuffle button.
- **Quick Security Tools:** 5 one-click action chips directly above the chat input (`Check URL`, `Password Audit`, `CVE Lookup`, `Breach Lookup`, `Scam Feed`).
- **Safe Password Auditing:** Checking a password in chat switches the input to masked mode and automatically redacts it to `[DIRAHASIAKAN]` before storing anything in SQLite.
- **Intent Inspection (`/api/explain`):** Expand any reply to see the matched intent, similarity score, `0.45` threshold, and top-3 candidates.
- **Session Summary Drawer:** View live session stats, top topics/tools, feed counts, and CSV exports without leaving the chat.

### 2. Threat Explorer (`/intel`)
- **URL & Phishing Scanner:** Checks URLs and domains against OpenPhish, Phishing Army, Mozilla Public Suffix List (ICANN vs. abused `PRIVATE` hosting), and Tranco Top Sites typosquatting detection (0–100 risk score).
- **Password Strength & Breach Audit:** Calculates entropy (bits), offline brute-force crack time, NIST SP 800-63B Rev. 4 length compliance (`>= 15` chars), and checks Have I Been Pwned via *k-anonymity* (only the first 5 SHA-1 hex characters are sent; passwords are never stored).
- **Searchable Threat Catalog:** Browse and search **CISA KEV** (actively exploited CVEs), **HIBP Breaches**, and **TurnBackHoax.id** reports, with one-click CSV export and live feed sync.

### 3. Analytics & Monitoring (`/admin/aegis`)
- Tracks total queries, intent recognition rate, 7-day daily activity, most-asked topics, unrecognized queries, and sync status across all 8 feeds.

---

## Threat Intelligence Sources (8 Live Feeds)

`scraper.py` aggregates real public datasets into `data/threat_intel.db`:

| Source | Data Collected | Purpose in AegisBot |
| :--- | :--- | :--- |
| **OpenPhish** | Active phishing URLs | Exact malicious URL detection |
| **Phishing Army** | Active phishing domain blocklist | Domain reputation & TLD statistics |
| **Tranco Top Sites** | Global & `.id` popular legitimate domains | Legitimacy check & typosquatting detection |
| **IANA Root Zone** | Official Top-Level Domains (TLDs) | Domain extension validation |
| **Mozilla Public Suffix List** | ICANN & `PRIVATE` hosting suffixes | Detecting abused free subdomains (e.g., `workers.dev`) |
| **CISA KEV** | Actively exploited CVEs | Live CVE & vendor vulnerability lookup |
| **Have I Been Pwned** | Verified data breach catalog + *k-anonymity* API | Breach search & privacy-preserving password audit |
| **TurnBackHoax.id (Mafindo)** | Indonesian hoax & scam reports (RSS) | Local scam & fraud feed |

---

## How It Works

Incoming messages at `/api/chat` follow a dual-path pipeline:
1. **Deterministic Security Tools (Priority):** If a query contains a URL, a password-check command, a `CVE-YYYY-NNNN` ID, or a catalog lookup request, `ThreatIntelAnalyzer` (`chatbot/security_tools.py`) handles it directly against `data/threat_intel.db`.
2. **Hybrid Rule-Based NLP:** Otherwise, `ChatbotEngine` (`chatbot/engine.py`) normalizes slang, removes stopwords, and scores against 40 intents in `themes/aegis.json` using a weighted formula:
   - `0.4 * Jaccard + 0.3 * Fuzzy (SequenceMatcher) + 0.3 * Coverage`
   - Matches at threshold `>= 0.45` with non-repeating response selection; queries below `0.45` trigger a polite domain-guiding fallback.

---

## Evaluation & Tests

- **Intent Classification Benchmark (`python evaluate.py --tema aegis`):** **100.0%** across 56 test queries (all 40 intents + 5 out-of-domain fallbacks) at threshold `0.45`.
- **URL Scanner Benchmark (`python evaluate_url.py`):** Recorded on snapshot `2026-12-10` (`151,193` phishing domains in `data/threat_intel.db`; see [`evaluasi/url_benchmark.txt`](evaluasi/url_benchmark.txt)):
  - *Lookup-consistency check (`N = 800`):* `100.0%` precision/recall/F1 on sampled snapshot blocklist entries vs. Tranco allowlisted domains.
  - *Heuristic-only on synthetic unseen URLs (`N = 100`):* **83.05% precision**, **98.0% recall**, **89.91% F1**, **20.0% FPR** (`TP=49, FP=10, TN=40, FN=1`; false positives occurred on unlisted `.net` domains).
- **Automated Test Suite (`pytest -v`):** **53/53 passed** across `tests/test_app.py`, `tests/test_engine.py`, and `tests/test_intel.py`.

---

## Screenshots

| Assistant Home (`/`) | Active Chat & Tool Lookup |
| :---: | :---: |
| ![Assistant Home](screenshots/01-halaman-utama.png) | ![Active Chat](screenshots/02-chat-aegis.png) |

| Intent Inspection (`/api/explain`) | Session Summary Drawer |
| :---: | :---: |
| ![Intent Inspection](screenshots/03-mode-belajar.png) | ![Session Drawer](screenshots/04-admin-aegis.png) |

| Threat Explorer (`/intel`) | Evaluation & Pytest |
| :---: | :---: |
| ![Threat Explorer](screenshots/07-intel-explorer.png) | ![Pytest](screenshots/06-terminal-pytest.png) |

<details>
<summary>View 300-DPI Real-Data Charts (generated by <code>generate_charts.py</code>)</summary>

- ![System Architecture](charts/fig1_system_architecture.png)
- ![Threshold Sweep](charts/fig2_threshold_sweep.png)
- ![Top Phishing TLDs](charts/fig3_top_phishing_tlds.png)
- ![CISA KEV Vendors](charts/fig4_cisa_kev_vendors.png)
- ![HIBP Top Breaches](charts/fig5_hibp_top_breaches.png)

</details>

---

## Quick Start

Requires **Python 3.10+**.

```powershell
# 1. Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Sync live threat intelligence feeds into SQLite + CSV exports
python scraper.py --export

# 4. Start the Flask web app
python app.py
```

Open **`http://127.0.0.1:5000`** in your browser.

Useful commands:
```powershell
python evaluate.py --tema aegis --sweep   # Run NLP threshold sweep evaluation
python evaluate_url.py                    # Run URL scanner consistency & heuristic benchmark
pytest -v                                 # Run all 53 unit & integration tests
python cli.py --debug                     # Use the chatbot from terminal
```

> **Deployment Security Note:** `ADMIN_KEY` defaults to empty for local development, which leaves `/admin/aegis`, `/api/analytics/*`, `/api/intel/sync`, and intel CSV exports open without authentication. Set `ADMIN_KEY` via environment variable before deploying to a public host.

---

## Project Structure

```text
aegisbot/
├── app.py                   # Flask app, routes, REST API & CSV export
├── scraper.py               # 8-source threat intelligence scraper
├── evaluate.py              # NLP accuracy & threshold sweep evaluator
├── evaluate_url.py          # URL scanner consistency & heuristic benchmark
├── cli.py                   # Interactive terminal mode
├── generate_charts.py       # 300-DPI chart generator from SQLite & eval
├── generate_screenshots.py  # Automated UI & terminal screenshot script
├── chatbot/
│   ├── engine.py            # Text preprocessing, similarity & anti-repetition
│   ├── database.py          # Chat history & analytics queries (SQLite)
│   ├── intel_db.py          # Threat intel SQLite storage & CSV export
│   ├── domains.py           # Mozilla PSL domain parser
│   └── security_tools.py    # URL scanner, HIBP password audit & lookups
├── themes/aegis.json        # 40-intent cybersecurity knowledge base (503 patterns)
├── evaluasi/
│   ├── aegis.csv            # 56 NLP evaluation queries
│   └── url_benchmark.txt    # Recorded URL scanner benchmark snapshot (2026-12-10)
├── templates/               # Jinja2 HTML templates (base, chat, intel, admin, 404)
├── static/                  # CSS, JS & local assets
├── tests/                   # 53 pytest unit & integration tests
├── charts/                  # 300-DPI data analysis charts
└── screenshots/             # Application screenshots
```

---

**Author:** Muhammad Alvito Devanova (`24051130033`)
