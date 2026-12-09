"""
Aplikasi Web Chatbot Tematik dengan Flask (versi final).

Jalankan:
    python app.py
lalu buka http://127.0.0.1:5000
"""
import csv
import io
import os
import random
import time
import uuid
from datetime import date
from pathlib import Path

from flask import Flask, Response, abort, jsonify, render_template, request, session

from chatbot import ChatbotEngine, ChatHistory, ThreatIntelAnalyzer, ThreatIntelDB, load_themes
from chatbot.intel_db import SUMBER

BASE_DIR = Path(__file__).resolve().parent


def create_app(config: dict | None = None) -> Flask:
    """Application factory: memudahkan konfigurasi berbeda untuk pengujian."""
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "ganti-dengan-kunci-rahasia"),
        DATABASE=os.environ.get("DATABASE", str(BASE_DIR / "chat_history.db")),
        INTEL_DB=os.environ.get("INTEL_DB", str(BASE_DIR / "data" / "threat_intel.db")),
        THEMES_DIR=str(BASE_DIR / "themes"),
        THRESHOLD=float(os.environ.get("THRESHOLD", "0.45")),
        ADMIN_KEY=os.environ.get("ADMIN_KEY", ""),   # kosong = halaman admin terbuka
        MAX_LEN=500,
    )
    if config:
        app.config.update(config)

    # Muat semua tema dan buat satu engine per tema
    themes = load_themes(app.config["THEMES_DIR"])
    engines = {tid: ChatbotEngine(t, app.config["THRESHOLD"]) for tid, t in themes.items()}
    history = ChatHistory(app.config["DATABASE"])
    intel_db = ThreatIntelDB(app.config["INTEL_DB"])
    analyzer = ThreatIntelAnalyzer(intel_db)
    last_sync_ts = {"t": 0.0}

    def get_session_id() -> str:
        """Setiap pengunjung mendapat ID sesi unik yang disimpan di cookie."""
        if "sid" not in session:
            session["sid"] = uuid.uuid4().hex
        return session["sid"]

    def get_theme_or_404(theme_id: str) -> dict:
        if theme_id not in themes:
            abort(404, description=f"Tema '{theme_id}' tidak ditemukan")
        return themes[theme_id]

    def check_admin():
        kunci = app.config["ADMIN_KEY"]
        if kunci and request.args.get("key") != kunci:
            abort(403, description="Kunci admin salah atau tidak ada")

    def get_daily_suggestions(theme: dict, count: int = 4, target_date: date | None = None) -> list[dict]:
        """Pilih saran topik harian secara deterministik berdasarkan tanggal."""
        hari = target_date or date.today()
        pool = theme.get("daily_suggestions")
        if pool:
            rng = random.Random(f"{theme['id']}:{hari.isoformat()}")
            return rng.sample(pool, min(count, len(pool)))
        return [
            {"icon": "💬", "title": s, "subtitle": "Tanya topik ini", "prompt": s}
            for s in theme.get("suggestions", [])[:count]
        ]

    # ------------------------------------------------------------------ #
    # Halaman (mengembalikan HTML)
    # ------------------------------------------------------------------ #
    @app.route("/")
    def index():
        # Karena AegisBot adalah asisten utama, rute / langsung membuka chat tanpa perantara
        theme = get_theme_or_404("aegis")
        hari = date.today()
        return render_template(
            "chat.html",
            theme=theme,
            daily_suggestions=get_daily_suggestions(theme, target_date=hari),
            all_suggestions=theme.get("daily_suggestions", []),
            today_label=hari.strftime("%d %b %Y"),
            intel_counts=intel_db.counts(),
            last_success_at=intel_db.last_success_at(),
            threshold=app.config["THRESHOLD"],
            active_page="chat",
        )

    @app.route("/chat/<theme_id>")
    def chat_page(theme_id):
        theme = get_theme_or_404(theme_id)
        hari = date.today()
        return render_template(
            "chat.html",
            theme=theme,
            daily_suggestions=get_daily_suggestions(theme, target_date=hari),
            all_suggestions=theme.get("daily_suggestions", []),
            today_label=hari.strftime("%d %b %Y"),
            intel_counts=intel_db.counts(),
            last_success_at=intel_db.last_success_at(),
            threshold=app.config["THRESHOLD"],
            active_page="chat",
        )

    @app.route("/admin/<theme_id>")
    def admin_page(theme_id):
        check_admin()
        theme = get_theme_or_404(theme_id)
        return render_template(
            "admin.html", theme=theme,
            summary=history.summary(theme_id),
            stats=history.stats(theme_id),
            unknown=history.unknown_questions(theme_id),
            recent=history.recent_activity(theme_id),
            daily_counts=history.daily_counts(theme_id),
            intents_count=len(theme.get("intents", [])),
            sources=SUMBER,
            threshold=app.config["THRESHOLD"],
            intel={
                "counts": intel_db.counts(),
                "last_success_at": intel_db.last_success_at(),
                "last_sync": intel_db.last_sync(),
            },
            active_page="admin",
        )

    @app.route("/intel")
    def intel_page():
        theme = get_theme_or_404("aegis")
        return render_template(
            "intel.html",
            theme=theme,
            intel_counts=intel_db.counts(),
            last_success_at=intel_db.last_success_at(),
            sources=SUMBER,
            threshold=app.config["THRESHOLD"],
            active_page="intel",
        )

    # ------------------------------------------------------------------ #
    # REST API (mengembalikan JSON)
    # ------------------------------------------------------------------ #
    @app.get("/api/themes")
    def api_themes():
        return jsonify([
            {"id": t["id"], "name": t["name"], "description": t["description"]}
            for t in themes.values()
        ])

    @app.get("/api/suggestions/<theme_id>")
    def api_suggestions(theme_id):
        theme = get_theme_or_404(theme_id)
        date_param = request.args.get("date")
        try:
            target_date = date.fromisoformat(date_param) if date_param else date.today()
        except ValueError:
            return jsonify({"error": "Format tanggal harus YYYY-MM-DD"}), 400
        return jsonify({
            "date": target_date.isoformat(),
            "suggestions": get_daily_suggestions(theme, target_date=target_date),
        })

    @app.get("/api/analytics/<theme_id>")
    def api_analytics(theme_id):
        check_admin()
        theme = get_theme_or_404(theme_id)
        return jsonify({
            "summary": history.summary(theme_id),
            "stats": history.stats(theme_id),
            "unknown": history.unknown_questions(theme_id),
            "recent": history.recent_activity(theme_id),
            "daily_counts": history.daily_counts(theme_id),
            "intents_count": len(theme.get("intents", [])),
            "threshold": app.config["THRESHOLD"],
            "intel": {
                "counts": intel_db.counts(),
                "last_success_at": intel_db.last_success_at(),
                "last_sync": intel_db.last_sync(),
            },
        })

    @app.post("/api/chat")
    def api_chat():
        data = request.get_json(silent=True) or {}
        message = str(data.get("message", "")).strip()
        theme_id = data.get("theme", "")

        if theme_id not in engines:
            return jsonify({"error": "Tema tidak valid"}), 400
        if not message:
            return jsonify({"error": "Pesan tidak boleh kosong"}), 400
        if len(message) > app.config["MAX_LEN"]:
            return jsonify({"error": f"Pesan maksimal {app.config['MAX_LEN']} karakter"}), 400

        sid = get_session_id()
        result = analyzer.handle_chat(message) if theme_id == "aegis" else None
        if result is None:
            result = engines[theme_id].reply(message)

        stored_user_msg = result.get("redacted_message", message)
        history.add(sid, theme_id, "user", stored_user_msg, result["intent"], result["score"])
        history.add(sid, theme_id, "bot", result["reply"], result["intent"], result["score"])
        return jsonify(result)

    @app.post("/api/explain")
    def api_explain():
        """Tiga kandidat intent teratas: untuk belajar melihat cara bot 'berpikir'."""
        data = request.get_json(silent=True) or {}
        theme_id = data.get("theme", "")
        if theme_id not in engines:
            return jsonify({"error": "Tema tidak valid"}), 400
        message = str(data.get("message", ""))[: app.config["MAX_LEN"]]
        return jsonify({"threshold": app.config["THRESHOLD"],
                        "candidates": engines[theme_id].explain(message)})

    @app.get("/api/history/<theme_id>")
    def api_history(theme_id):
        get_theme_or_404(theme_id)
        return jsonify(history.get(get_session_id(), theme_id))

    @app.delete("/api/history/<theme_id>")
    def api_clear_history(theme_id):
        get_theme_or_404(theme_id)
        history.clear(get_session_id(), theme_id)
        return jsonify({"status": "ok"})

    @app.get("/api/stats/<theme_id>")
    def api_stats(theme_id):
        check_admin()
        get_theme_or_404(theme_id)
        return jsonify(history.stats(theme_id))

    # ------------------------------------------------------------------ #
    # Threat Intelligence & Ekspor CSV
    # ------------------------------------------------------------------ #
    def _csv_response(rows: list[dict], fieldnames: list[str], filename: str) -> Response:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})
        return Response(
            buf.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    @app.get("/api/intel/status")
    def api_intel_status():
        return jsonify({
            "counts": intel_db.counts(),
            "last_success_at": intel_db.last_success_at(),
            "last_sync": intel_db.last_sync(),
            "sources": SUMBER,
        })

    @app.post("/api/intel/sync")
    def api_intel_sync():
        check_admin()
        now = time.time()
        if not app.config.get("TESTING") and (now - last_sync_ts["t"]) < 60:
            sisa = int(60 - (now - last_sync_ts["t"]))
            return jsonify({"error": f"Tunggu {sisa} detik sebelum sinkronisasi ulang."}), 429
        data = request.get_json(silent=True) or {}
        sources = data.get("sources")
        import scraper as scraper_mod
        last_sync_ts["t"] = now
        results = scraper_mod.run_sync(app.config["INTEL_DB"], sources=sources)
        analyzer.refresh_cache()
        return jsonify({"results": results, "counts": intel_db.counts()})

    @app.post("/api/intel/check-url")
    def api_intel_check_url():
        data = request.get_json(silent=True) or {}
        url = str(data.get("url", "")).strip()
        if not url:
            return jsonify({"error": "URL tidak boleh kosong"}), 400
        return jsonify(analyzer.analyze_url(url))

    @app.post("/api/intel/check-password")
    def api_intel_check_password():
        data = request.get_json(silent=True) or {}
        pw = str(data.get("password", ""))
        if not pw:
            return jsonify({"error": "Password tidak boleh kosong"}), 400
        return jsonify(analyzer.analyze_password(pw))

    @app.get("/api/intel/kev")
    def api_intel_kev():
        q = request.args.get("q", "")
        limit = min(max(request.args.get("limit", 10, type=int), 1), 50)
        return jsonify(analyzer.search_kev(q, limit=limit))

    @app.get("/api/intel/breaches")
    def api_intel_breaches():
        q = request.args.get("q", "")
        limit = min(max(request.args.get("limit", 10, type=int), 1), 50)
        return jsonify(analyzer.search_breaches(q, limit=limit))

    @app.get("/api/intel/scams")
    def api_intel_scams():
        q = request.args.get("q", "")
        limit = min(max(request.args.get("limit", 10, type=int), 1), 50)
        return jsonify(analyzer.search_scam_reports(q, limit=limit))

    @app.get("/api/export/history/<theme_id>")
    def api_export_history(theme_id):
        get_theme_or_404(theme_id)
        rows = history.get(get_session_id(), theme_id, limit=500)
        return _csv_response(
            rows,
            ["sender", "text", "intent", "score", "created_at"],
            f"aegisbot-riwayat-{theme_id}.csv",
        )

    @app.get("/api/export/intel/<table>")
    def api_export_intel(table):
        check_admin()
        allowed = {"phishing_urls", "phishing_domains", "kev", "breaches", "scam_reports"}
        if table not in allowed:
            abort(404, description=f"Tabel intel '{table}' tidak ditemukan")
        rows = intel_db.query(f"SELECT * FROM {table} LIMIT 5000")
        fields = list(rows[0].keys()) if rows else ["empty"]
        return _csv_response(rows, fields, f"aegisbot-intel-{table}.csv")

    @app.errorhandler(403)
    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": err.description}), err.code
        return render_template("404.html", message=err.description, code=err.code), err.code

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
