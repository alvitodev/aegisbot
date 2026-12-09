// =====================================================================
// AegisBot Assistant Workspace & Interactive Explainability
// =====================================================================
const messagesEl = document.getElementById("messages");
const chatActiveHead = document.getElementById("chat-active-head");
const form = document.getElementById("chat-form");
const input = document.getElementById("chat-input");
const btnNewChat = document.getElementById("btn-new-chat");
const learnMode = document.getElementById("learn-mode");
const learnModeLabel = document.getElementById("learn-mode-label");
const toastContainer = document.getElementById("toast-container");
const pwModeBar = document.getElementById("pw-mode-bar");
const pwModeCancel = document.getElementById("pw-mode-cancel");

// Drawer elements
const btnStats = document.getElementById("btn-stats");
const btnRailSummary = document.getElementById("btn-rail-summary");
const statsDrawer = document.getElementById("stats-drawer");
const statsBackdrop = document.getElementById("stats-drawer-backdrop");
const btnCloseDrawer = document.getElementById("btn-close-drawer");

// Modal elements
const confirmModalBackdrop = document.getElementById("confirm-modal-backdrop");
const btnCancelClear = document.getElementById("btn-cancel-clear");
const btnConfirmClear = document.getElementById("btn-confirm-clear");

let lastUserMessage = "";
let passwordInputMode = false;
let topicOffset = 0;

// ---------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------
function showToast(message, duration = 2200) {
  if (!toastContainer) return;
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.textContent = message;
  toastContainer.appendChild(toast);
  requestAnimationFrame(() => toast.classList.add("toast-visible"));
  setTimeout(() => {
    toast.classList.remove("toast-visible");
    setTimeout(() => toast.remove(), 250);
  }, duration);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function setPasswordMode(enabled) {
  passwordInputMode = enabled;
  if (!input) return;
  if (enabled) {
    input.type = "password";
    input.placeholder = "Masukkan kata sandi untuk diaudit (otomatis disamarkan)...";
    if (pwModeBar) pwModeBar.hidden = false;
  } else {
    input.type = "text";
    input.placeholder = "Tulis pertanyaan, tempel URL, atau ketik perintah...";
    if (pwModeBar) pwModeBar.hidden = true;
  }
  input.focus();
}

function setActiveChatMode(isActive) {
  if (chatActiveHead) chatActiveHead.hidden = !isActive;
}

if (learnMode && learnModeLabel) {
  learnMode.addEventListener("change", () => {
    learnModeLabel.textContent = learnMode.checked
      ? "Auto-inspeksi: Aktif"
      : "Auto-inspeksi: Mati";
  });
}

// ---------------------------------------------------------------------
// Card Formatting for Bot Replies
// ---------------------------------------------------------------------
function classifyBotTone(text, meta) {
  const lowerText = String(text || "").toLowerCase();
  const lowerMeta = String(meta || "").toLowerCase();
  if (
    lowerText.includes("berbahaya") ||
    lowerText.includes("bocor (tidak aman)") ||
    lowerText.includes("jangan instal") ||
    lowerText.includes("ditemukan di blocklist")
  ) {
    return "danger";
  }
  if (
    lowerText.includes("mencurigakan") ||
    lowerText.includes("waspada") ||
    lowerMeta.includes("tidak dikenali")
  ) {
    return "warn";
  }
  return "neutral";
}

function resolveEyebrow(meta) {
  const m = String(meta || "").toLowerCase();
  if (m.includes("url_check")) return "AEGISBOT / PEMINDAI TAUTAN";
  if (m.includes("password_check")) return "AEGISBOT / AUDIT SANDI";
  if (m.includes("cve_lookup")) return "AEGISBOT / CISA KEV";
  if (m.includes("breach_lookup")) return "AEGISBOT / KATALOG HIBP";
  if (m.includes("scam_feed")) return "AEGISBOT / HOAKS & SCAM";
  return "AEGISBOT / PANDUAN";
}

function splitHeadlineAndBody(text) {
  const raw = String(text || "").trim();
  const lines = raw.split(/\r?\n/);
  if (lines.length > 1 && lines[0].length <= 90) {
    return { headline: lines[0], body: lines.slice(1).join("\n").trim() };
  }
  const dotIdx = raw.indexOf(". ");
  if (dotIdx > 8 && dotIdx < 78) {
    return { headline: raw.slice(0, dotIdx + 1), body: raw.slice(dotIdx + 2).trim() };
  }
  return { headline: "", body: raw };
}

function addMessage(sender, text, meta = null, userQuery = "") {
  setActiveChatMode(true);

  const row = document.createElement("div");
  row.className = `msg-row msg-${sender}`;

  if (sender === "user") {
    const bubble = document.createElement("div");
    bubble.className = "user-pill";
    const textSpan = document.createElement("span");
    textSpan.className = "bubble-text";
    textSpan.textContent = text;
    bubble.appendChild(textSpan);
    row.appendChild(bubble);
    messagesEl.appendChild(row);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return bubble;
  }

  // Bot structured card
  const tone = classifyBotTone(text, meta);
  const card = document.createElement("article");
  card.className = `bot-card tone-${tone}`;

  const eyebrow = document.createElement("div");
  eyebrow.className = "bot-eyebrow";
  eyebrow.textContent = resolveEyebrow(meta);
  card.appendChild(eyebrow);

  const { headline, body } = splitHeadlineAndBody(text);
  if (headline) {
    const h = document.createElement("h3");
    h.className = "bot-headline";
    h.textContent = headline;
    card.appendChild(h);
  }
  if (body) {
    const p = document.createElement("div");
    p.className = "bot-body";
    p.textContent = body;
    card.appendChild(p);
  }

  // Action bar
  const actions = document.createElement("div");
  actions.className = "bot-actions";

  if (String(meta || "").includes("tool:")) {
    const explorerLink = document.createElement("a");
    explorerLink.className = "action-pill action-pill-mint";
    explorerLink.href = THEME.intelUrl || "/intel";
    explorerLink.innerHTML = '<span>Buka di Penjelajah</span><span aria-hidden="true">&#8599;</span>';
    actions.appendChild(explorerLink);
  }

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "action-pill";
  copyBtn.title = "Salin panduan ini ke clipboard";
  copyBtn.innerHTML =
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>' +
    "<span>Salin</span>";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      copyBtn.querySelector("span").textContent = "Disalin";
      showToast("Teks berhasil disalin ke clipboard");
      setTimeout(() => {
        if (copyBtn.querySelector("span")) copyBtn.querySelector("span").textContent = "Salin";
      }, 1800);
    } catch {
      showToast("Gagal menyalin teks.");
    }
  });
  actions.appendChild(copyBtn);

  if (meta) {
    const inspectBtn = document.createElement("button");
    inspectBtn.type = "button";
    inspectBtn.className = "action-pill";
    inspectBtn.setAttribute("aria-expanded", "false");
    inspectBtn.title = "Lihat penjelasan kecocokan maksud & kandidat teratas";
    inspectBtn.innerHTML =
      '<span>Inspeksi maksud</span>' +
      '<svg class="chev" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';

    let explainPanel = null;
    inspectBtn.addEventListener("click", async () => {
      const expanded = inspectBtn.getAttribute("aria-expanded") === "true";
      if (expanded) {
        inspectBtn.setAttribute("aria-expanded", "false");
        if (explainPanel) explainPanel.hidden = true;
      } else {
        inspectBtn.setAttribute("aria-expanded", "true");
        if (!explainPanel) {
          const queryToInspect = userQuery || lastUserMessage || text;
          explainPanel = await createExplainPanel(queryToInspect, meta);
          card.appendChild(explainPanel);
        } else {
          explainPanel.hidden = false;
        }
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }
    });

    actions.appendChild(inspectBtn);

    if (learnMode && learnMode.checked) {
      inspectBtn.click();
    }
  }

  card.appendChild(actions);
  row.appendChild(card);
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return card;
}

function addTypingIndicator() {
  const row = document.createElement("div");
  row.className = "msg-row msg-bot";
  const card = document.createElement("div");
  card.className = "bot-card typing-card";
  card.setAttribute("aria-label", "AegisBot sedang memproses...");
  card.innerHTML = '<span class="typing-dots"><span></span><span></span><span></span></span>';
  row.appendChild(card);
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

async function createExplainPanel(text, meta) {
  const panel = document.createElement("div");
  panel.className = "inspect-box";

  if (String(meta || "").includes("tool:")) {
    panel.innerHTML = `
      <div class="inspect-kicker">INSPEKSI MAKSUD</div>
      <div class="inspect-summary">Alat deterministik &middot; ${escapeHtml(meta)}</div>
      <p class="inspect-note">Pesan diproses langsung oleh modul analisis threat intelligence (skor kecocokan alat: 100%).</p>
    `;
    return panel;
  }

  try {
    const res = await fetch("/api/explain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, theme: THEME.id }),
    });
    const data = await res.json();
    const cands = data.candidates || [];
    const top = cands[0];
    const threshPct = Math.round((data.threshold || 0.45) * 100);
    const topPct = top ? Math.round(top.score * 100) : 0;

    const listItems = cands
      .map((c, idx) => {
        const pct = Math.round(c.score * 100);
        const passed = c.score >= data.threshold;
        return `<li class="${passed ? "cand-pass" : "cand-fail"}">${idx + 1}. <strong>${escapeHtml(c.intent)}</strong> &middot; ${pct}% <span class="cand-pattern">(pola: &ldquo;${escapeHtml(c.pattern)}&rdquo;)</span></li>`;
      })
      .join("");

    panel.innerHTML = `
      <div class="inspect-kicker">INSPEKSI MAKSUD</div>
      <div class="inspect-summary">${top ? `${escapeHtml(top.intent)} &middot; ${topPct}%` : "Tidak ada kandidat"} &nbsp;|&nbsp; Ambang: ${threshPct}% (${data.threshold})</div>
      <ol class="inspect-list">${listItems}</ol>
    `;
  } catch {
    panel.textContent = "Gagal memuat penjelasan maksud.";
  }
  return panel;
}

// ---------------------------------------------------------------------
// Welcome State (Figma Compact Hero + 4 Rotating Daily Topics)
// ---------------------------------------------------------------------
function getTopicBatch() {
  const pool =
    THEME.allSuggestions && THEME.allSuggestions.length >= 4
      ? THEME.allSuggestions
      : THEME.dailySuggestions || [];
  if (pool.length <= 4) return pool;
  const start = (topicOffset * 4) % pool.length;
  const out = [];
  for (let i = 0; i < 4; i++) {
    out.push(pool[(start + i) % pool.length]);
  }
  return out;
}

function topicSvg(index) {
  const icons = [
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="20" x="5" y="2" rx="2"/><path d="M12 18h.01"/></svg>',
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>',
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6"/><path d="m15.5 7.5 3 3L22 7l-3-3"/></svg>',
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M1.42 9a16 16 0 0 1 21.16 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/></svg>',
  ];
  return icons[index % icons.length];
}

function renderTopicGrid(container, items) {
  container.innerHTML = items
    .map(
      (item, idx) => `
      <button type="button" class="topic-card" data-prompt="${escapeHtml(item.prompt)}">
        <span class="topic-icon" aria-hidden="true">${topicSvg(idx)}</span>
        <span class="topic-text">
          <strong>${escapeHtml(item.title)}</strong>
          <small>${escapeHtml(item.subtitle)}</small>
        </span>
        <span class="topic-arrow" aria-hidden="true">&#8599;</span>
      </button>
    `
    )
    .join("");

  container.querySelectorAll(".topic-card").forEach((card) => {
    card.addEventListener("click", () => {
      const prompt = card.getAttribute("data-prompt");
      if (prompt) sendMessage(prompt);
    });
  });
}

function renderWelcomeState() {
  setActiveChatMode(false);
  messagesEl.innerHTML = "";

  const box = document.createElement("div");
  box.className = "welcome-stage";
  box.innerHTML = `
    <div class="hero-card">
      <div class="hero-copy">
        <span class="eyebrow">ASISTEN KEAMANAN PRIBADI</span>
        <h1 class="hero-title">Lebih tenang<br>di dunia digital.</h1>
        <p class="hero-desc">Curiga dengan tautan, file APK, atau permintaan transfer? Ceritakan situasinya. Saya bantu menentukan langkah aman.</p>
      </div>
      <div class="hero-radar" aria-hidden="true">
        <img src="${escapeHtml(THEME.radarUrl)}" alt="" width="240" height="170">
      </div>
    </div>

    <div class="topics-header">
      <h2>Topik pilihan hari ini</h2>
      <button id="btn-rotate-topics" type="button" class="btn-outline btn-xs" title="Tampilkan 4 topik lainnya">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>
        <span>Ganti topik</span>
      </button>
    </div>

    <div id="topics-grid" class="topics-grid"></div>
  `;

  messagesEl.appendChild(box);
  const grid = box.querySelector("#topics-grid");
  renderTopicGrid(grid, THEME.dailySuggestions || getTopicBatch());

  const rotateBtn = box.querySelector("#btn-rotate-topics");
  if (rotateBtn) {
    rotateBtn.addEventListener("click", () => {
      topicOffset += 1;
      renderTopicGrid(grid, getTopicBatch());
    });
  }
}

// ---------------------------------------------------------------------
// Send Message & History
// ---------------------------------------------------------------------
async function sendMessage(text) {
  const welcome = messagesEl.querySelector(".welcome-stage");
  if (welcome) welcome.remove();

  const isPwCmd = /^(?:cek|uji|tes|periksa)\s+(?:password|pass|pw|sandi)\s+/i.test(text);
  const displayQuery = isPwCmd ? "Audit sandi · •••••••• (disamarkan & tidak disimpan)" : text;

  lastUserMessage = displayQuery;
  const userBubble = addMessage("user", displayQuery);
  const typingRow = addTypingIndicator();
  input.disabled = true;

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, theme: THEME.id }),
    });
    const data = await res.json();
    typingRow.remove();

    if (!res.ok) {
      addMessage("bot", `Galat: ${data.error}`);
      return;
    }

    if (data.redacted_message && userBubble) {
      const uText = userBubble.querySelector(".bubble-text");
      if (uText) uText.textContent = "Audit sandi · •••••••• (disamarkan & tidak disimpan)";
      lastUserMessage = data.redacted_message;
      showToast("Kata sandi disamarkan otomatis dari riwayat demi privasi");
    }

    let meta;
    if (data.intent && data.intent.startsWith("tool:")) {
      const toolName = data.tool || data.intent.replace("tool:", "");
      meta = `tool: ${toolName} · live intel`;
    } else {
      meta = data.intent
        ? `intent: ${data.intent} · skor ${data.score.toFixed(2)}`
        : `tidak dikenali · skor ${data.score.toFixed(2)}`;
    }

    addMessage("bot", data.reply, meta, lastUserMessage);
  } catch (err) {
    typingRow.remove();
    addMessage("bot", "Gagal terhubung ke server. Periksa koneksi Anda.");
    console.error(err);
  } finally {
    input.disabled = false;
    input.focus();
  }
}

async function loadHistory() {
  try {
    const res = await fetch(`/api/history/${THEME.id}`);
    const rows = await res.json();
    if (!rows || rows.length === 0) {
      renderWelcomeState();
      return;
    }
    messagesEl.innerHTML = "";
    let lastQuery = "";
    rows.forEach((r) => {
      if (r.sender === "user") {
        lastQuery = r.text;
        const shownText =
          r.text === "cek password [DIRAHASIAKAN]"
            ? "Audit sandi · •••••••• (disamarkan & tidak disimpan)"
            : r.text;
        addMessage("user", shownText);
      } else {
        const meta = r.intent
          ? (r.intent.startsWith("tool:") ? `tool: ${r.intent.replace("tool:", "")} · live intel` : `intent: ${r.intent} · skor ${Number(r.score || 0).toFixed(2)}`)
          : (r.score !== null ? `tidak dikenali · skor ${Number(r.score).toFixed(2)}` : null);
        addMessage("bot", r.text, meta, lastQuery);
      }
    });
  } catch {
    renderWelcomeState();
  }
}

// ---------------------------------------------------------------------
// Slide-Over Session Summary Drawer
// ---------------------------------------------------------------------
async function openAnalyticsDrawer() {
  if (!statsDrawer || !statsBackdrop) return;
  statsDrawer.hidden = false;
  statsBackdrop.hidden = false;
  requestAnimationFrame(() => {
    statsDrawer.classList.add("drawer-open");
    statsBackdrop.classList.add("backdrop-open");
  });

  try {
    const res = await fetch(`/api/analytics/${THEME.id}`);
    if (!res.ok) return;
    const data = await res.json();
    renderDrawerData(data);
  } catch (err) {
    console.error("Gagal memuat analitik:", err);
  }
}

function closeAnalyticsDrawer() {
  if (!statsDrawer || !statsBackdrop) return;
  statsDrawer.classList.remove("drawer-open");
  statsBackdrop.classList.remove("backdrop-open");
  setTimeout(() => {
    statsDrawer.hidden = true;
    statsBackdrop.hidden = true;
  }, 220);
}

function renderDrawerData(data) {
  const sum = data.summary || {};
  document.getElementById("stat-total").textContent = sum.total ?? 0;
  document.getElementById("stat-rate").textContent = (sum.persen_dikenali ?? 0) + "%";
  document.getElementById("stat-failed").textContent = sum.tidak_dikenali ?? 0;
  document.getElementById("stat-sessions").textContent = sum.sesi ?? 0;
  document.getElementById("drawer-threshold").textContent = `${Math.round((data.threshold ?? 0.45) * 100)}%`;

  const intentWrap = document.getElementById("drawer-intent-container");
  if (!data.stats || data.stats.length === 0) {
    intentWrap.innerHTML = '<p class="muted empty-mini">Belum ada aktivitas obrolan pada sesi ini.</p>';
  } else {
    intentWrap.innerHTML = data.stats
      .slice(0, 6)
      .map(
        (s) => `
        <div class="drawer-feed-row">
          <span>${escapeHtml(s.intent)}</span>
          <strong>${s.jumlah}</strong>
        </div>`
      )
      .join("");
  }

  if (data.intel && data.intel.counts) {
    const c = data.intel.counts;
    const setTxt = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = Number(val || 0).toLocaleString("id-ID");
    };
    setTxt("intel-count-urls", c.phishing_urls);
    setTxt("intel-count-phishing", c.phishing_domains);
    setTxt("intel-count-kev", c.kev);
    setTxt("intel-count-breaches", c.breaches);
    setTxt("intel-count-tranco", c.legit_domains);
    setTxt("intel-count-scams", c.scam_reports);
    const syncEl = document.getElementById("intel-last-sync");
    if (syncEl) {
      syncEl.textContent = data.intel.last_success_at ? `${data.intel.last_success_at}` : "Live";
    }
  }
}

const btnSyncIntel = document.getElementById("btn-sync-intel");
if (btnSyncIntel) {
  btnSyncIntel.addEventListener("click", async () => {
    const label = btnSyncIntel.querySelector("span");
    const prev = label ? label.textContent : "Sinkron data";
    btnSyncIntel.disabled = true;
    if (label) label.textContent = "Menyinkronkan...";
    try {
      const res = await fetch("/api/intel/sync", { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Gagal sinkronisasi data.");
      } else {
        showToast("Data intelijen ancaman berhasil diperbarui");
        await openAnalyticsDrawer();
      }
    } catch {
      showToast("Gagal terhubung saat sinkronisasi.");
    } finally {
      btnSyncIntel.disabled = false;
      if (label) label.textContent = prev;
    }
  });
}

// ---------------------------------------------------------------------
// Tool Chips, Form Submit, Modals & Listeners
// ---------------------------------------------------------------------
document.querySelectorAll(".tool-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const tool = chip.getAttribute("data-tool");
    if (tool === "password") {
      setPasswordMode(true);
      input.value = "";
      return;
    }
    setPasswordMode(false);
    if (tool === "url") {
      input.value = "cek link ";
      input.focus();
    } else if (tool === "cve") {
      sendMessage("CVE terbaru");
    } else if (tool === "breach") {
      sendMessage("Kebocoran data terbesar");
    } else if (tool === "scam") {
      sendMessage("Penipuan terbaru");
    }
  });
});

if (pwModeCancel) {
  pwModeCancel.addEventListener("click", () => {
    input.value = "";
    setPasswordMode(false);
  });
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const rawVal = input.value.trim();
  if (!rawVal) return;

  const payloadText = passwordInputMode && !/^(?:cek|uji|tes|periksa)\s+/i.test(rawVal)
    ? `cek password ${rawVal}`
    : rawVal;

  input.value = "";
  if (passwordInputMode) setPasswordMode(false);
  sendMessage(payloadText);
});

if (btnNewChat) {
  btnNewChat.addEventListener("click", () => {
    confirmModalBackdrop.hidden = false;
    requestAnimationFrame(() => confirmModalBackdrop.classList.add("modal-open"));
  });
}
if (btnCancelClear) {
  btnCancelClear.addEventListener("click", () => {
    confirmModalBackdrop.classList.remove("modal-open");
    setTimeout(() => (confirmModalBackdrop.hidden = true), 200);
  });
}
if (btnConfirmClear) {
  btnConfirmClear.addEventListener("click", async () => {
    confirmModalBackdrop.classList.remove("modal-open");
    setTimeout(() => (confirmModalBackdrop.hidden = true), 200);
    try {
      await fetch(`/api/history/${THEME.id}`, { method: "DELETE" });
      renderWelcomeState();
      showToast("Percakapan baru dimulai");
    } catch {
      showToast("Gagal mereset sesi.");
    }
  });
}

if (btnStats) btnStats.addEventListener("click", openAnalyticsDrawer);
if (btnRailSummary) btnRailSummary.addEventListener("click", openAnalyticsDrawer);
if (btnCloseDrawer) btnCloseDrawer.addEventListener("click", closeAnalyticsDrawer);
if (statsBackdrop) statsBackdrop.addEventListener("click", closeAnalyticsDrawer);

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (statsDrawer && !statsDrawer.hidden) closeAnalyticsDrawer();
    if (confirmModalBackdrop && !confirmModalBackdrop.hidden) {
      confirmModalBackdrop.classList.remove("modal-open");
      setTimeout(() => (confirmModalBackdrop.hidden = true), 200);
    }
  }
});

if (input) setTimeout(() => input.focus(), 150);
loadHistory();
