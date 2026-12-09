"""Evaluasi empiris pemindai URL (`ThreatIntelAnalyzer.analyze_url`) pada data nyata & sintetis.

Mengukur TP, FP, TN, FN, Precision, Recall, F1-Score, dan False Positive Rate (FPR)
pada dua skenario:
1. Benchmark A (Pipeline Penuh: Blocklist + Heuristik) pada 400 indikator phishing
   nyata (200 OpenPhish + 200 Phishing Army) vs 400 domain sah Tranco.
2. Benchmark B (Heuristik Saja pada URL Unseen di luar blocklist) pada 50 URL
   tiruan/phishing sintetis vs 50 domain HTTPS aman sintetis.
"""
import random
from pathlib import Path

from chatbot.intel_db import ThreatIntelDB
from chatbot.security_tools import ThreatIntelAnalyzer


def compute_metrics(tp: int, fp: int, tn: int, fn: int) -> dict:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    acc = (tp + tn) / (tp + fp + tn + fn) if (tp + fp + tn + fn) else 0.0
    return {
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": round(precision * 100, 2),
        "recall": round(recall * 100, 2),
        "f1": round(f1 * 100, 2),
        "fpr": round(fpr * 100, 2),
        "accuracy": round(acc * 100, 2),
    }


def evaluate_pairs(analyzer: ThreatIntelAnalyzer, positives: list[str], negatives: list[str], threshold: int = 30) -> dict:
    tp = fp = tn = fn = 0
    for url in positives:
        if analyzer.analyze_url(url)["risk_score"] >= threshold:
            tp += 1
        else:
            fn += 1
    for url in negatives:
        if analyzer.analyze_url(url)["risk_score"] >= threshold:
            fp += 1
        else:
            tn += 1
    return compute_metrics(tp, fp, tn, fn)


def main():
    db_path = Path(__file__).resolve().parent / "data" / "threat_intel.db"
    db = ThreatIntelDB(db_path)
    analyzer = ThreatIntelAnalyzer(db)
    rng = random.Random(42)

    # Benchmark A: Full Pipeline (Snapshot Blocklists + Heuristics)
    openphish_rows = [r["url"] for r in db.query("SELECT url FROM phishing_urls")]
    army_rows = [f"https://{r['domain']}/" for r in db.query("SELECT domain FROM phishing_domains")]
    tranco_rows = [f"https://{r['domain']}/" for r in db.query("SELECT domain FROM legit_domains")]

    pos_a = rng.sample(openphish_rows, min(200, len(openphish_rows))) + rng.sample(army_rows, min(200, len(army_rows)))
    neg_a = rng.sample(tranco_rows, min(400, len(tranco_rows)))
    res_a = evaluate_pairs(analyzer, pos_a, neg_a)

    # Benchmark B: Heuristic-Only on Unseen Lookalike URLs (No Blocklist Match)
    existing_urls = set(openphish_rows)
    existing_doms = {r["domain"] for r in db.query("SELECT domain FROM phishing_domains")}

    brands = ["google", "facebook", "microsoft", "apple", "paypal", "netflix", "amazon", "instagram", "tokopedia", "bca"]
    lure_words = ["login", "verify", "secure", "account", "update"]
    pos_b = []
    for i in range(20):
        b = brands[i % len(brands)]
        w = lure_words[i % len(lure_words)]
        cand = f"http://{b}-{w}-check{i}.workers.dev/signin"
        pos_b.append(cand)
    for i in range(15):
        b = brands[i % len(brands)]
        typo = b[:-1] + "1" + b[-1] if len(b) > 3 else b + "1"
        cand = f"https://{typo}.xyz/login"
        if cand not in existing_urls and f"{typo}.xyz" not in existing_doms:
            pos_b.append(cand)
    for i in range(15):
        pos_b.append(f"http://192.168.{10 + i}.{20 + i}/verify")

    benign_words = ["kampus", "pustaka", "arsip", "jurnal", "komunitas", "berita", "riset", "edukasi", "proyek", "portal"]
    benign_tlds = [".org", ".ac.id", ".or.id", ".edu", ".net"]
    neg_b = []
    for i in range(50):
        w = benign_words[i % len(benign_words)]
        tld = benign_tlds[i % len(benign_tlds)]
        neg_b.append(f"https://{w}-contoh-{i}{tld}/info")

    res_b = evaluate_pairs(analyzer, pos_b[:50], neg_b[:50])

    print("=== URL Scanner Evaluation (risk_score >= 30) ===")
    print(f"Benchmark A (Full Pipeline, N={len(pos_a)+len(neg_a)}): {res_a}")
    print(f"Benchmark B (Heuristic-Only Unseen, N=100): {res_b}")


if __name__ == "__main__":
    main()
