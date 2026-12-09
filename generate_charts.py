"""Generator grafik publikasi 300 DPI untuk Laporan UAS & README AegisBot.

Seluruh metrik dan angka diambil langsung dari:
- `data/threat_intel.db` (hasil scraping 8 feed publik nyata)
- `evaluate.py` & `evaluasi/aegis.csv` (evaluasi empiris NLP rule-based)
- `themes/aegis.json` (basis pengetahuan 40 intent)
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

from chatbot.intel_db import ThreatIntelDB
from evaluate import baca_data, evaluasi

BASE_DIR = Path(__file__).resolve().parent
CHARTS_DIR = BASE_DIR / "charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

TEAL = "#0f766e"
TEAL_LIGHT = "#14b8a6"
SLATE = "#334155"
CORAL = "#dc2626"
AMBER = "#d97706"
BLUE = "#2563eb"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#cbd5e1",
    "axes.linewidth": 0.8,
    "figure.facecolor": "#ffffff",
    "axes.facecolor": "#ffffff",
})


def fig1_architecture():
    fig, ax = plt.subplots(figsize=(9.5, 5.2), dpi=300)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6)
    ax.axis("off")

    def box(x, y, w, h, title, sub="", fc="#f8fafc", ec=SLATE, tc="#0f172a"):
        p = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.14",
            facecolor=fc, edgecolor=ec, linewidth=1.4
        )
        ax.add_patch(p)
        if sub:
            ax.text(x + w / 2, y + h * 0.65, title, ha="center", va="center",
                    fontsize=8.5, fontweight="bold", color=tc)
            ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center",
                    fontsize=7.2, color="#475569")
        else:
            ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                    fontsize=8.5, fontweight="bold", color=tc)

    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color="#475569", lw=1.3))

    ax.text(5.0, 5.72, "AegisBot Dual-Path Architecture: Hybrid NLP + Real-Time Threat Intelligence",
            ha="center", va="center", fontsize=10.5, fontweight="bold", color="#0f172a")

    box(0.2, 2.55, 1.5, 0.9, "User Input", "Chat / URL /\nPassword / CVE", fc="#ecfeff", ec=TEAL, tc=TEAL)
    box(2.1, 2.55, 1.65, 0.9, "Entity & Tool\nRouter", "handle_chat()\nRegex & Command", fc="#eff6ff", ec=BLUE, tc="#1e3a8a")

    # Branch A: Threat Intel Tools
    box(4.2, 3.8, 2.5, 1.35, "Branch A: Security Tools",
        "URL Phishing + Tranco Typosquat\nPassword Entropy + HIBP k-Anon\nCISA KEV / Breach / Scam Lookup",
        fc="#f0fdfa", ec=TEAL, tc=TEAL)
    box(4.2, 0.75, 2.5, 1.35, "Branch B: Rule-Based NLP",
        "preprocess() + NORMALISASI\n0.4*Jaccard + 0.3*Fuzzy + 0.3*Cov\nThreshold 0.45 + Anti-Repetition",
        fc="#fffbeb", ec=AMBER, tc="#92400e")

    # External / KB Sources
    box(7.1, 4.35, 2.65, 0.85, "8 Public Threat Feeds",
        "scraper.py -> threat_intel.db\n+ Live HIBP k-Anonymity API", fc="#f8fafc", ec="#64748b")
    box(7.1, 0.85, 2.65, 0.85, "Knowledge Base JSON",
        "themes/aegis.json (40 Intents,\n497+ Patterns, 198 Responses)", fc="#f8fafc", ec="#64748b")

    # Output & Privacy
    box(7.1, 2.55, 2.65, 1.0, "Privacy Masking & Output",
        "Redact Passwords -> chat_history.db\nWeb UI / Explorer / CSV Export",
        fc="#fef2f2", ec=CORAL, tc="#991b1b")

    arrow(1.75, 3.0, 2.05, 3.0)
    arrow(3.78, 3.25, 4.15, 4.35)
    arrow(3.78, 2.75, 4.15, 1.5)
    arrow(7.1, 4.75, 6.75, 4.75)
    arrow(7.1, 1.25, 6.75, 1.25)
    arrow(6.75, 4.1, 7.08, 3.2)
    arrow(6.75, 1.75, 7.08, 2.8)

    out = CHARTS_DIR / "fig1_system_architecture.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out.name}")


def fig2_threshold_sweep():
    theme = json.loads((BASE_DIR / "themes" / "aegis.json").read_text(encoding="utf-8"))
    data = baca_data("aegis")
    thresholds = [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.70]
    accs = [round(evaluasi(theme, data, th)[0] * 100, 1) for th in thresholds]

    fig, ax = plt.subplots(figsize=(6.8, 4.0), dpi=300)
    ax.plot(thresholds, accs, marker="o", linewidth=2.4, markersize=7, color=TEAL, label="Classification Accuracy")
    ax.axvline(0.45, color=CORAL, linestyle="--", linewidth=1.4, label="Selected Threshold (0.45)")
    ax.scatter([0.45], [accs[thresholds.index(0.45)]], color=CORAL, s=80, zorder=5)

    for th, acc in zip(thresholds, accs):
        offset_y = 2.2 if th != 0.45 else -5.5
        ax.annotate(f"{acc:.1f}%", (th, acc), textcoords="offset points",
                    xytext=(0, offset_y), ha="center", fontsize=8, fontweight="bold",
                    color=CORAL if th == 0.45 else SLATE)

    ax.set_title(f"NLP Threshold Sweep Evaluation ({len(data)} Independent Test Queries)",
                 fontsize=10.5, fontweight="bold", pad=10)
    ax.set_xlabel("Similarity Threshold", fontsize=9)
    ax.set_ylabel("Accuracy (%)", fontsize=9)
    ax.set_ylim(42, 108)
    ax.set_xlim(0.27, 0.73)
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="lower left", fontsize=8.5)

    out = CHARTS_DIR / "fig2_threshold_sweep.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out.name}:", list(zip(thresholds, accs)))


def fig3_top_phishing_tlds(db: ThreatIntelDB):
    total = db.scalar("SELECT COUNT(*) FROM phishing_domains") or 0
    rows = db.query(
        "SELECT tld, COUNT(*) AS cnt FROM phishing_domains "
        "GROUP BY tld ORDER BY cnt DESC LIMIT 10"
    )
    tlds = [f".{r['tld']}" for r in reversed(rows)]
    cnts = [r["cnt"] for r in reversed(rows)]

    fig, ax = plt.subplots(figsize=(6.8, 4.2), dpi=300)
    bars = ax.barh(tlds, cnts, color=TEAL, height=0.65)
    for b, c in zip(bars, cnts):
        pct = (100 * c / total) if total else 0
        ax.text(c + max(cnts) * 0.015, b.get_y() + b.get_height() / 2,
                f"{c:,} ({pct:.1f}%)", va="center", fontsize=8, color=SLATE)

    ax.set_title(f"Top 10 Phishing TLDs (OpenPhish + Phishing Army, N={total:,})",
                 fontsize=10.2, fontweight="bold", pad=10)
    ax.set_xlabel("Number of Unique Phishing Domains", fontsize=9)
    ax.set_xlim(0, max(cnts) * 1.24 if cnts else 10)
    ax.grid(axis="x", linestyle=":", alpha=0.6)

    out = CHARTS_DIR / "fig3_top_phishing_tlds.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out.name}:", [(r["tld"], r["cnt"]) for r in rows])


def fig4_cisa_kev_vendors(db: ThreatIntelDB):
    total = db.scalar("SELECT COUNT(*) FROM kev") or 0
    rows = db.query(
        "SELECT vendor, "
        "SUM(CASE WHEN lower(ransomware_use) = 'known' THEN 1 ELSE 0 END) AS ransom, "
        "SUM(CASE WHEN lower(ransomware_use) != 'known' THEN 1 ELSE 0 END) AS other, "
        "COUNT(*) AS total "
        "FROM kev GROUP BY vendor ORDER BY total DESC LIMIT 10"
    )
    vendors = [r["vendor"] for r in reversed(rows)]
    ransom = [r["ransom"] for r in reversed(rows)]
    other = [r["other"] for r in reversed(rows)]

    fig, ax = plt.subplots(figsize=(6.8, 4.2), dpi=300)
    ax.barh(vendors, ransom, color=CORAL, height=0.65, label="Known Ransomware Campaign Use")
    ax.barh(vendors, other, left=ransom, color=BLUE, height=0.65, label="Other Exploited CVEs")

    for i, (r_cnt, o_cnt) in enumerate(zip(ransom, other)):
        tot = r_cnt + o_cnt
        ax.text(tot + max(r + o for r, o in zip(ransom, other)) * 0.015, i,
                f"{tot:,}", va="center", fontsize=8, color=SLATE, fontweight="bold")

    ax.set_title(f"Top 10 Vendors in CISA KEV Catalog (N={total:,} CVEs)",
                 fontsize=10.2, fontweight="bold", pad=10)
    ax.set_xlabel("Number of Actively Exploited Vulnerabilities", fontsize=9)
    max_tot = max(r + o for r, o in zip(ransom, other)) if vendors else 10
    ax.set_xlim(0, max_tot * 1.15)
    ax.grid(axis="x", linestyle=":", alpha=0.6)
    ax.legend(loc="lower right", fontsize=8)

    out = CHARTS_DIR / "fig4_cisa_kev_vendors.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out.name}:", [(r["vendor"], r["total"], r["ransom"]) for r in rows])


def fig5_hibp_top_breaches(db: ThreatIntelDB):
    total = db.scalar("SELECT COUNT(*) FROM breaches") or 0
    rows = db.query(
        "SELECT title, pwn_count FROM breaches WHERE is_verified = 1 "
        "ORDER BY pwn_count DESC LIMIT 10"
    )
    titles = [r["title"][:28] for r in reversed(rows)]
    millions = [r["pwn_count"] / 1_000_000 for r in reversed(rows)]

    fig, ax = plt.subplots(figsize=(6.8, 4.2), dpi=300)
    bars = ax.barh(titles, millions, color=AMBER, height=0.65)
    for b, m in zip(bars, millions):
        ax.text(m + max(millions) * 0.015, b.get_y() + b.get_height() / 2,
                f"{m:,.1f}M", va="center", fontsize=8, color=SLATE)

    ax.set_title(f"Top 10 Largest Verified Breaches in HIBP (N={total:,} Incidents)",
                 fontsize=10.2, fontweight="bold", pad=10)
    ax.set_xlabel("Compromised Accounts (Millions)", fontsize=9)
    ax.set_xlim(0, max(millions) * 1.18 if millions else 10)
    ax.grid(axis="x", linestyle=":", alpha=0.6)

    out = CHARTS_DIR / "fig5_hibp_top_breaches.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out.name}:", [(r["title"], r["pwn_count"]) for r in rows])


def main():
    db = ThreatIntelDB(BASE_DIR / "data" / "threat_intel.db")
    fig1_architecture()
    fig2_threshold_sweep()
    fig3_top_phishing_tlds(db)
    fig4_cisa_kev_vendors(db)
    fig5_hibp_top_breaches(db)
    print("\nDatabase counts:", db.counts())


if __name__ == "__main__":
    main()
