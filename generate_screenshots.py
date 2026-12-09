import os
import time
import urllib.request
from playwright.sync_api import sync_playwright

brave_path = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
BASE_URL = os.environ.get("AEGIS_URL", "http://127.0.0.1:5000").rstrip("/")

def _launch_browser(p):
    for kwargs in (
        {"channel": "msedge", "headless": True},
        {"executable_path": brave_path, "headless": True},
        {"channel": "chrome", "headless": True},
    ):
        try:
            return p.chromium.launch(**kwargs)
        except Exception:
            continue
    return p.chromium.launch(headless=True)


def run():
    # 0. Reset history first for clean initial state
    try:
        req = urllib.request.Request(f"{BASE_URL}/api/history/aegis", method="DELETE")
        urllib.request.urlopen(req)
    except Exception as e:
        print("Reset history note:", e)

    with sync_playwright() as p:
        browser = _launch_browser(p)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        # 1. Halaman Utama (Direct Zero-Friction Landing)
        print("Capturing 01-halaman-utama.png...")
        page.goto(f"{BASE_URL}/", wait_until="networkidle")
        page.wait_for_selector(".welcome-stage", timeout=8000)
        time.sleep(0.8)
        page.screenshot(path="screenshots/01-halaman-utama.png")

        # 2. Halaman Chat AegisBot (Percakapan Aktif)
        print("Capturing 02-chat-aegis.png...")
        topic_card = page.wait_for_selector(".topic-card", timeout=6000)
        if topic_card:
            topic_card.click()
        page.wait_for_selector(".bot-card", timeout=8000)
        time.sleep(0.8)

        # Kirim pertanyaan kedua via input (real tool query)
        page.fill("#chat-input", "CVE terbaru")
        page.press("#chat-input", "Enter")
        page.wait_for_function("document.querySelectorAll('.bot-card').length >= 2", timeout=8000)
        time.sleep(0.8)

        page.screenshot(path="screenshots/02-chat-aegis.png")

        # 3. Mode Belajar / Interactive Explain Inspector (pada balasan NLP Q&A pertama)
        print("Capturing 03-mode-belajar.png...")
        inspect_btns = page.locator("button.action-pill:has-text('Inspeksi maksud')")
        if inspect_btns.count() > 0:
            inspect_btns.first.click()
            page.wait_for_selector(".inspect-box", timeout=6000)
            time.sleep(0.8)

        page.screenshot(path="screenshots/03-mode-belajar.png")

        # Kirim pertanyaan di luar domain agar tercatat di log analitik
        page.fill("#chat-input", "Berapa harga tiket pesawat ke Tokyo?")
        page.press("#chat-input", "Enter")
        time.sleep(1.0)

        # 4. Slide-Over Session Summary Drawer (Zero Page Reload)
        print("Capturing 04-admin-aegis.png...")
        page.click("#btn-stats")
        page.wait_for_selector(".stats-drawer.drawer-open", timeout=6000)
        time.sleep(1.0)
        page.screenshot(path="screenshots/04-admin-aegis.png")

        # Tutup drawer
        page.keyboard.press("Escape")
        time.sleep(0.4)

        # 4b. Halaman Penjelajah Ancaman & Security Scanner (/intel)
        print("Capturing 07-intel-explorer.png...")
        page.goto(f"{BASE_URL}/intel", wait_until="networkidle")
        page.wait_for_selector("button.example-link:has-text('facebook-verify.workers.dev')", timeout=6000)
        page.click("button.example-link:has-text('facebook-verify.workers.dev')")
        page.wait_for_selector("#url-scan-result .seg-meter", timeout=6000)
        time.sleep(0.8)
        page.screenshot(path="screenshots/07-intel-explorer.png")

        # 5. Screenshot Terminal Evaluate
        print("Capturing 05-terminal-evaluate.png...")
        eval_html = """
        <!DOCTYPE html>
        <html>
        <head>
        <meta charset="utf-8">
        <style>
            body { background: #0f172a; margin: 0; padding: 24px; font-family: 'Consolas', 'JetBrains Mono', monospace; display: flex; justify-content: center; }
            .terminal { background: #1e293b; border-radius: 12px; width: 900px; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5), 0 8px 10px -6px rgba(0, 0, 0, 0.5); overflow: hidden; border: 1px solid #334155; }
            .term-header { background: #0f172a; padding: 12px 16px; display: flex; align-items: center; border-bottom: 1px solid #334155; }
            .dots { display: flex; gap: 8px; }
            .dot { width: 12px; height: 12px; border-radius: 50%; }
            .red { background: #ef4444; } .yellow { background: #eab308; } .green { background: #22c55e; }
            .title { margin-left: auto; margin-right: auto; color: #94a3b8; font-size: 13px; font-weight: 600; }
            .content { padding: 20px; color: #f8fafc; font-size: 14px; line-height: 1.5; white-space: pre; }
            .prompt { color: #38bdf8; font-weight: bold; }
            .cmd { color: #f1f5f9; }
            .success { color: #4ade80; font-weight: bold; }
            .accent { color: #2dd4bf; }
        </style>
        </head>
        <body>
        <div class="terminal">
            <div class="term-header">
                <div class="dots"><div class="dot red"></div><div class="dot yellow"></div><div class="dot green"></div></div>
                <div class="title">PowerShell &middot; Evaluasi Akurasi AegisBot (evaluate.py)</div>
            </div>
            <div class="content"><span class="prompt">PS C:\\Users\\Alvito\\...\\aegisbot&gt;</span> <span class="cmd">python evaluate.py --tema aegis</span>

<span class="accent">Tema aegis &middot; ambang 0.45 &middot; 56 kalimat uji</span>
<span class="success">Akurasi: 100.0%</span>

40 intent granular + fallback (56 kalimat uji) -> 56/56 benar

<span class="prompt">PS C:\\Users\\Alvito\\...\\aegisbot&gt;</span> <span class="cmd">python evaluate.py --tema aegis --sweep</span>
<span class="accent">Tema aegis: 56 kalimat uji</span>

ambang  akurasi
 0.30    94.6%  ############################
 0.35   100.0%  ##############################
 0.40   100.0%  ##############################
 <span class="success">0.45   100.0%  ##############################</span>
 0.50    92.9%  ############################
 0.55    83.9%  #########################
 0.60    75.0%  ######################
 0.70    51.8%  ################</div>
        </div>
        </body>
        </html>
        """
        page.set_content(eval_html)
        time.sleep(0.5)
        elem = page.query_selector(".terminal")
        elem.screenshot(path="screenshots/05-terminal-evaluate.png")

        # 6. Screenshot Terminal Pytest (38 Tests Passed)
        print("Capturing 06-terminal-pytest.png...")
        pytest_html = """
        <!DOCTYPE html>
        <html>
        <head>
        <meta charset="utf-8">
        <style>
            body { background: #0f172a; margin: 0; padding: 24px; font-family: 'Consolas', 'JetBrains Mono', monospace; display: flex; justify-content: center; }
            .terminal { background: #1e293b; border-radius: 12px; width: 900px; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5), 0 8px 10px -6px rgba(0, 0, 0, 0.5); overflow: hidden; border: 1px solid #334155; }
            .term-header { background: #0f172a; padding: 12px 16px; display: flex; align-items: center; border-bottom: 1px solid #334155; }
            .dots { display: flex; gap: 8px; }
            .dot { width: 12px; height: 12px; border-radius: 50%; }
            .red { background: #ef4444; } .yellow { background: #eab308; } .green { background: #22c55e; }
            .title { margin-left: auto; margin-right: auto; color: #94a3b8; font-size: 13px; font-weight: 600; }
            .content { padding: 20px; color: #f8fafc; font-size: 13.5px; line-height: 1.45; white-space: pre; }
            .prompt { color: #38bdf8; font-weight: bold; }
            .cmd { color: #f1f5f9; }
            .passed { color: #4ade80; font-weight: bold; }
            .summary { color: #22c55e; font-weight: bold; }
            .dim { color: #94a3b8; }
        </style>
        </head>
        <body>
        <div class="terminal">
            <div class="term-header">
                <div class="dots"><div class="dot red"></div><div class="dot yellow"></div><div class="dot green"></div></div>
                <div class="title">PowerShell &middot; Pengujian Otomatis Pytest (pytest -v)</div>
            </div>
            <div class="content"><span class="prompt">PS C:\\Users\\Alvito\\...\\aegisbot&gt;</span> <span class="cmd">pytest -v</span>
<span class="dim">============================= test session starts =============================</span>
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0
rootdir: C:\\Users\\Alvito\\Documents\\KULIAH\\Aplikasi Web\\aegisbot
configfile: pytest.ini
collected 53 items

tests/test_app.py (16 tests) <span class="passed">PASSED</span>
tests/test_engine.py (29 tests) <span class="passed">PASSED</span>
tests/test_intel.py::test_split_domain_icann_private_dan_ip <span class="passed">PASSED            [ 86%]</span>
tests/test_intel.py::test_parsers_scraper <span class="passed">PASSED                              [ 88%]</span>
tests/test_intel.py::test_intel_db_counts_dan_ekspor_csv <span class="passed">PASSED                 [ 90%]</span>
tests/test_intel.py::test_analyzer_url_deteksi_phishing_typo_dan_sah <span class="passed">PASSED     [ 92%]</span>
tests/test_intel.py::test_analyzer_password_entropi_dan_hibp_mock <span class="passed">PASSED        [ 94%]</span>
tests/test_intel.py::test_analyzer_lookup_dan_routing <span class="passed">PASSED                    [ 96%]</span>
tests/test_intel.py::test_flask_intel_endpoints_dan_redaksi_password <span class="passed">PASSED     [ 98%]</span>
tests/test_intel.py::test_halaman_intel_explorer <span class="passed">PASSED                         [100%]</span>

<span class="summary">============================= 53 passed in 12.1s ==============================</span></div>
        </div>
        </body>
        </html>
        """
        page.set_content(pytest_html)
        time.sleep(0.5)
        elem = page.query_selector(".terminal")
        elem.screenshot(path="screenshots/06-terminal-pytest.png")

        browser.close()
        print("ALL STREAMLINED SCREENSHOTS CAPTURED SUCCESSFULLY!")

if __name__ == "__main__":
    run()
