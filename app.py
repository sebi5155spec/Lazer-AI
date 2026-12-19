import os
import json
import base64
import secrets
from flask import Flask, request, redirect, session, render_template_string
from google import genai
from google.genai import types

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("RENDER") is not None
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024  # max 12 MB pentru poze

APP_PASSWORD = os.environ.get("APP_PASSWORD", "schimba_parola_asta")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
MODEL_NAME = "gemini-3.5-flash-lite"
IMAGE_MODEL = "imagen-3.0-generate-002"
HISTORY_FILE = "chat_history.json"

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_history(items):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(items[-100:], f, ensure_ascii=False, indent=2)


history = load_history()

SHARED_BG_CSS = """
    :root {
      --bg: #07090f;
      --panel: rgba(14, 19, 31, 0.86);
      --card: rgba(22, 29, 46, 0.9);
      --user: linear-gradient(135deg, #2563eb, #4f46e5);
      --border: rgba(96, 165, 250, 0.22);
      --text: #eef4ff;
      --muted: #9fb0c9;
      --accent: #38bdf8;
      --accent2: #818cf8;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      overflow-x: hidden;
    }
    .fx-layer {
      position: fixed;
      inset: 0;
      z-index: 0;
      pointer-events: none;
      overflow: hidden;
      background:
        radial-gradient(circle at 18% 15%, rgba(56, 189, 248, 0.20), transparent 42%),
        radial-gradient(circle at 82% 20%, rgba(129, 140, 248, 0.22), transparent 45%),
        radial-gradient(circle at 50% 95%, rgba(37, 99, 235, 0.16), transparent 50%);
    }
    .fx-grid {
      position: absolute;
      inset: -40px;
      background-image:
        linear-gradient(rgba(148, 163, 184, 0.06) 1px, transparent 1px),
        linear-gradient(90deg, rgba(148, 163, 184, 0.06) 1px, transparent 1px);
      background-size: 36px 36px;
      mask-image: radial-gradient(circle at 50% 45%, #000 35%, transparent 85%);
      animation: gridDrift 18s linear infinite;
    }
    @keyframes gridDrift {
      from { transform: translate3d(0, 0, 0); }
      to { transform: translate3d(36px, 36px, 0); }
    }
    .brand-title {
      font-weight: 900;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      background: linear-gradient(90deg, #ffffff 0%, #38bdf8 48%, #a78bfa 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      filter: drop-shadow(0 0 16px rgba(56, 189, 248, 0.35));
    }
"""

LOGIN_HTML = """<!doctype html>
<html lang="ro">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Lazer AI — Login</title>
  <style>
""" + SHARED_BG_CSS + """
    body {
      display: grid;
      place-items: center;
      min-height: 100dvh;
      padding: 16px;
    }
    .box {
      position: relative;
      z-index: 1;
      width: 100%;
      max-width: 390px;
      background: var(--panel);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 26px;
      box-shadow: 0 20px 60px rgba(0, 0, 0, 0.55), 0 0 30px rgba(56, 189, 248, 0.12);
    }
    .brand-title.login-logo {
      font-size: 34px;
      text-align: center;
      margin: 0 0 6px;
    }
    .sub {
      text-align: center;
      color: var(--muted);
      font-size: 13px;
      margin: 0 0 20px;
    }
    input, button {
      width: 100%;
      padding: 12px 14px;
      border-radius: 12px;
      font-size: 15px;
    }
    input {
      background: rgba(11, 15, 25, 0.9);
      color: var(--text);
      border: 1px solid var(--border);
      margin-bottom: 12px;
      outline: none;
    }
    input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.18);
    }
    button {
      background: var(--user);
      color: #fff;
      border: 0;
      font-weight: 700;
      cursor: pointer;
    }
    .err { color: #f87171; font-size: 14px; margin: 0 0 12px; text-align: center; }
  </style>
</head>
<body>
  <div class="fx-layer"><div class="fx-grid"></div></div>
  <div class="box">
    <h1 class="brand-title login-logo">Lazer AI</h1>
    <p class="sub">Acces securizat</p>
    {% if error %}<p class="err">{{ error }}</p>{% endif %}
    <form method="post">
      <input type="password" name="password" placeholder="Parola" required>
      <button type="submit">Intră</button>
    </form>
  </div>
</body>
</html>"""

CHAT_HTML = """<!doctype html>
<html lang="ro">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Lazer AI</title>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/styles/github-dark.min.css">
  <style>
""" + SHARED_BG_CSS + """
    body {
      height: 100dvh;
      display: flex;
      flex-direction: column;
    }
    #particles {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
    }
    header {
      position: relative;
      z-index: 2;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 14px 20px;
      background: var(--panel);
      backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
    }
    .brand-wrap { display: flex; align-items: baseline; gap: 10px; }
    .brand-title.hdr-logo {
      font-size: clamp(24px, 4vw, 36px);
      line-height: 1;
      margin: 0;
    }
    .badge {
      font-size: 11px;
      padding: 3px 8px;
      border-radius: 999px;
      color: var(--accent);
      border: 1px solid rgba(56, 189, 248, 0.35);
      background: rgba(56, 189, 248, 0.08);
    }
    .actions { display: flex; align-items: center; gap: 8px; }
    .ghost-btn, header a {
      color: var(--text);
      text-decoration: none;
      font-size: 13px;
      padding: 7px 12px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: rgba(255, 255, 255, 0.03);
      cursor: pointer;
    }
    .ghost-btn:hover, header a:hover { border-color: var(--accent); }
    #log {
      position: relative;
      z-index: 1;
      flex: 1;
      overflow-y: auto;
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      max-width: 980px;
      width: 100%;
      margin: 0 auto;
    }
    .msg {
      padding: 13px 16px;
      border-radius: 14px;
      line-height: 1.55;
      max-width: 88%;
      word-wrap: break-word;
      animation: popIn 0.18s ease-out;
    }
    @keyframes popIn {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .msg.user {
      align-self: flex-end;
      background: var(--user);
      color: #fff;
      white-space: pre-wrap;
      box-shadow: 0 8px 24px rgba(37, 99, 235, 0.3);
    }
    .msg.ai {
      align-self: flex-start;
      background: var(--card);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
    }
    .msg.ai p:first-child { margin-top: 0; }
    .msg.ai p:last-child { margin-bottom: 0; }
    .msg img.chat-img {
      display: block;
      max-width: min(100%, 420px);
      border-radius: 10px;
      margin-top: 8px;
      border: 1px solid var(--border);
    }
    .dl-link {
      display: inline-block;
      margin-top: 6px;
      font-size: 12px;
      color: var(--accent);
      text-decoration: none;
    }
    .code-wrap {
      position: relative;
      margin: 12px 0;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid var(--border);
      background: #090d16;
    }
    .code-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 7px 12px;
      background: rgba(255, 255, 255, 0.04);
      font-size: 12px;
      color: var(--muted);
      border-bottom: 1px solid var(--border);
    }
    .copy-btn {
      background: rgba(56, 189, 248, 0.14);
      color: #e0f2fe;
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 7px;
      padding: 4px 10px;
      font-size: 12px;
      cursor: pointer;
    }
    .copy-btn:hover { background: rgba(56, 189, 248, 0.25); }
    pre { margin: 0; overflow-x: auto; }
    pre code { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 13px; }
    .composer {
      position: relative;
      z-index: 2;
      background: var(--panel);
      backdrop-filter: blur(14px);
      border-top: 1px solid var(--border);
      padding: 10px 20px 14px;
    }
    #previewWrap {
      display: none;
      max-width: 980px;
      margin: 0 auto 8px;
      align-items: center;
      gap: 10px;
      font-size: 12px;
      color: var(--muted);
    }
    #previewWrap img {
      width: 44px;
      height: 44px;
      object-fit: cover;
      border-radius: 8px;
      border: 1px solid var(--border);
    }
    form {
      display: flex;
      gap: 8px;
      max-width: 980px;
      width: 100%;
      margin: 0 auto;
    }
    .icon-btn {
      padding: 0 13px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: rgba(255, 255, 255, 0.04);
      color: var(--text);
      font-size: 15px;
      cursor: pointer;
      display: grid;
      place-items: center;
    }
    .icon-btn:hover { border-color: var(--accent); }
    input[type="text"] {
      flex: 1;
      padding: 13px 15px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: rgba(11, 15, 25, 0.9);
      color: var(--text);
      font-size: 15px;
      outline: none;
    }
    input[type="text"]:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.16);
    }
    button[type="submit"] {
      padding: 13px 18px;
      border-radius: 12px;
      border: 0;
      background: var(--user);
      color: #fff;
      font-weight: 700;
      cursor: pointer;
    }
  </style>
</head>
<body>
  <div class="fx-layer">
    <div class="fx-grid"></div>
    <canvas id="particles"></canvas>
  </div>
  <header>
    <div class="brand-wrap">
      <h1 class="brand-title hdr-logo">Lazer AI</h1>
      <span class="badge">PRO</span>
    </div>
    <div class="actions">
      <button type="button" class="ghost-btn" id="clearBtn">Clear</button>
      <a href="/logout">Ieși</a>
    </div>
  </header>

  <div id="log"></div>

  <div class="composer">
    <div id="previewWrap">
      <img id="previewImg" alt="preview">
      <span id="previewName"></span>
      <button type="button" class="ghost-btn" id="removeImg">✕</button>
    </div>
    <form id="f">
      <input type="file" id="fileInput" accept="image/*" hidden>
      <button type="button" class="icon-btn" id="attachBtn" title="Încarcă poză">📎</button>
      <button type="button" class="icon-btn" id="genImgBtn" title="Generează poză (/img)">🎨</button>
      <input type="text" id="m" autocomplete="off" placeholder="Scrie un mesaj sau /img descriere poză...">
      <button type="submit">Trimite</button>
    </form>
  </div>

  <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/highlight.min.js"></script>
  <script>
    const canvas = document.getElementById("particles");
    const ctx = canvas.getContext("2d");
    let dots = [];
    function resizeCanvas() {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
      dots = Array.from({ length: 42 }, () => ({
        x: Math.random() * canvas.width,
        y: Math.random() * canvas.height,
        r: Math.random() * 1.8 + 0.6,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        a: Math.random() * 0.55 + 0.15
      }));
    }
    window.addEventListener("resize", resizeCanvas);
    resizeCanvas();
    (function draw() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const d of dots) {
        d.x = (d.x + d.vx + canvas.width) % canvas.width;
        d.y = (d.y + d.vy + canvas.height) % canvas.height;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(56, 189, 248, ${d.a})`;
        ctx.fill();
      }
      requestAnimationFrame(draw);
    })();

    const log = document.getElementById("log");
    const f = document.getElementById("f");
    const m = document.getElementById("m");
    const clearBtn = document.getElementById("clearBtn");
    const attachBtn = document.getElementById("attachBtn");
    const genImgBtn = document.getElementById("genImgBtn");
    const fileInput = document.getElementById("fileInput");
    const previewWrap = document.getElementById("previewWrap");
    const previewImg = document.getElementById("previewImg");
    const previewName = document.getElementById("previewName");
    const removeImg = document.getElementById("removeImg");

    let selectedImageB64 = null;
    let selectedMime = null;

    attachBtn.onclick = () => fileInput.click();
    genImgBtn.onclick = () => {
      if (!m.value.startsWith("/img ")) m.value = "/img " + m.value;
      m.focus();
    };
    removeImg.onclick = () => {
      selectedImageB64 = null;
      selectedMime = null;
      fileInput.value = "";
      previewWrap.style.display = "none";
    };
    fileInput.onchange = () => {
      const file = fileInput.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        selectedMime = file.type || "image/png";
        selectedImageB64 = reader.result.split(",")[1];
        previewImg.src = reader.result;
        previewName.textContent = file.name;
        previewWrap.style.display = "flex";
      };
      reader.readAsDataURL(file);
    };

    clearBtn.onclick = async () => {
      await fetch("/api/clear", { method: "POST" });
      log.innerHTML = "";
    };

    function addUserMsg(text, imgDataUrl) {
      const d = document.createElement("div");
      d.className = "msg user";
      if (text) d.textContent = text;
      if (imgDataUrl) {
        const img = document.createElement("img");
        img.src = imgDataUrl;
        img.className = "chat-img";
        d.appendChild(img);
      }
      log.appendChild(d);
      log.scrollTop = log.scrollHeight;
    }

    function enhanceCodeBlocks(container) {
      container.querySelectorAll("pre").forEach((pre) => {
        if (pre.parentElement.classList.contains("code-wrap")) return;
        const code = pre.querySelector("code");
        const lang = (code?.className.match(/language-([\\w-]+)/) || [])[1] || "code";

        const wrap = document.createElement("div");
        wrap.className = "code-wrap";

        const bar = document.createElement("div");
        bar.className = "code-bar";

        const label = document.createElement("span");
        label.textContent = lang;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "copy-btn";
        btn.textContent = "Copy";
        btn.onclick = async () => {
          await navigator.clipboard.writeText(code ? code.innerText : pre.innerText);
          btn.textContent = "Copied!";
          setTimeout(() => (btn.textContent = "Copy"), 1500);
        };

        bar.append(label, btn);
        pre.parentNode.insertBefore(wrap, pre);
        wrap.append(bar, pre);
        if (code) hljs.highlightElement(code);
      });
    }

    function addAiMsg(markdownText, imgDataUrl) {
      const d = document.createElement("div");
      d.className = "msg ai";
      if (markdownText) {
        d.innerHTML = marked.parse(markdownText);
        enhanceCodeBlocks(d);
      }
      if (imgDataUrl) {
        const img = document.createElement("img");
        img.src = imgDataUrl;
        img.className = "chat-img";
        d.appendChild(img);
        const dl = document.createElement("a");
        dl.href = imgDataUrl;
        dl.download = "lazer-ai.png";
        dl.className = "dl-link";
        dl.textContent = "⬇ Descarcă poza";
        d.appendChild(dl);
      }
      log.appendChild(d);
      log.scrollTop = log.scrollHeight;
      return d;
    }

    (async () => {
      const res = await fetch("/api/history");
      if (!res.ok) return;
      const items = await res.json();
      for (const it of items) {
        if (it.role === "user") addUserMsg(it.text, it.image);
        else addAiMsg(it.text, it.image);
      }
    })();

    f.onsubmit = async (e) => {
      e.preventDefault();
      const text = m.value.trim();
      if (!text && !selectedImageB64) return;

      const imgB64 = selectedImageB64;
      const mime = selectedMime;
      const dataUrl = imgB64 ? `data:${mime};base64,${imgB64}` : null;

      m.value = "";
      removeImg.onclick();
      addUserMsg(text, dataUrl);

      const isGenImg = text.toLowerCase().startsWith("/img ");
      const thinking = addAiMsg(isGenImg ? "_Generez poza..._" : "_Se gândește..._");

      try {
        const res = await fetch(isGenImg ? "/api/image" : "/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            isGenImg
              ? { prompt: text.slice(5).trim() }
              : { message: text, image_b64: imgB64, mime_type: mime }
          )
        });
        const data = await res.json();
        thinking.remove();
        if (data.error) addAiMsg("Eroare: " + data.error);
        else addAiMsg(data.reply || "", data.image || null);
      } catch (err) {
        thinking.remove();
        addAiMsg("Eroare de rețea: " + err.message);
      }
    };
  </script>
</body>
</html>"""


import os
import secrets
from flask import Flask, request, redirect, session, render_template_string
from google import genai

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("RENDER") is not None

APP_PASSWORD = os.environ.get("APP_PASSWORD", "schimba_parola_asta")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
MODEL_NAME = "gemini-3.5-flash-lite"

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
chats = {}

SHARED_BG_CSS = """
    :root {
      --bg: #07090f;
      --panel: rgba(14, 19, 31, 0.86);
      --card: rgba(22, 29, 46, 0.9);
      --user: linear-gradient(135deg, #2563eb, #4f46e5);
      --border: rgba(96, 165, 250, 0.22);
      --text: #eef4ff;
      --muted: #9fb0c9;
      --accent: #38bdf8;
      --accent2: #818cf8;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      overflow-x: hidden;
    }
    .fx-layer {
      position: fixed;
      inset: 0;
      z-index: 0;
      pointer-events: none;
      overflow: hidden;
      background:
        radial-gradient(circle at 18% 15%, rgba(56, 189, 248, 0.20), transparent 42%),
        radial-gradient(circle at 82% 20%, rgba(129, 140, 248, 0.22), transparent 45%),
        radial-gradient(circle at 50% 95%, rgba(37, 99, 235, 0.16), transparent 50%);
    }
    .fx-grid {
      position: absolute;
      inset: -40px;
      background-image:
        linear-gradient(rgba(148, 163, 184, 0.06) 1px, transparent 1px),
        linear-gradient(90deg, rgba(148, 163, 184, 0.06) 1px, transparent 1px);
      background-size: 36px 36px;
      mask-image: radial-gradient(circle at 50% 45%, #000 35%, transparent 85%);
      animation: gridDrift 18s linear infinite;
    }
    @keyframes gridDrift {
      from { transform: translate3d(0, 0, 0); }
      to { transform: translate3d(36px, 36px, 0); }
    }
    .brand-title {
      font-weight: 900;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      background: linear-gradient(90deg, #ffffff 0%, #38bdf8 48%, #a78bfa 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      filter: drop-shadow(0 0 16px rgba(56, 189, 248, 0.35));
    }
"""

LOGIN_HTML = """<!doctype html>
<html lang="ro">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Lazer AI — Login</title>
  <style>
""" + SHARED_BG_CSS + """
    body {
      display: grid;
      place-items: center;
      min-height: 100dvh;
      padding: 16px;
    }
    .box {
      position: relative;
      z-index: 1;
      width: 100%;
      max-width: 390px;
      background: var(--panel);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 26px;
      box-shadow: 0 20px 60px rgba(0, 0, 0, 0.55), 0 0 30px rgba(56, 189, 248, 0.12);
    }
    .brand-title.login-logo {
      font-size: 34px;
      text-align: center;
      margin: 0 0 6px;
    }
    .sub {
      text-align: center;
      color: var(--muted);
      font-size: 13px;
      margin: 0 0 20px;
    }
    input, button {
      width: 100%;
      padding: 12px 14px;
      border-radius: 12px;
      font-size: 15px;
    }
    input {
      background: rgba(11, 15, 25, 0.9);
      color: var(--text);
      border: 1px solid var(--border);
      margin-bottom: 12px;
      outline: none;
    }
    input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.18);
    }
    button {
      background: var(--user);
      color: #fff;
      border: 0;
      font-weight: 700;
      cursor: pointer;
    }
    .err { color: #f87171; font-size: 14px; margin: 0 0 12px; text-align: center; }
  </style>
</head>
<body>
  <div class="fx-layer"><div class="fx-grid"></div></div>
  <div class="box">
    <h1 class="brand-title login-logo">Lazer AI</h1>
    <p class="sub">Acces securizat</p>
    {% if error %}<p class="err">{{ error }}</p>{% endif %}
    <form method="post">
      <input type="password" name="password" placeholder="Parola" required>
      <button type="submit">Intră</button>
    </form>
  </div>
</body>
</html>"""

CHAT_HTML = """<!doctype html>
<html lang="ro">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Lazer AI</title>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/styles/github-dark.min.css">
  <style>
""" + SHARED_BG_CSS + """
    body {
      height: 100dvh;
      display: flex;
      flex-direction: column;
    }
    #particles {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
    }
    header {
      position: relative;
      z-index: 2;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 14px 20px;
      background: var(--panel);
      backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
    }
    .brand-wrap { display: flex; align-items: baseline; gap: 10px; }
    .brand-title.hdr-logo {
      font-size: clamp(24px, 4vw, 36px);
      line-height: 1;
      margin: 0;
    }
    .badge {
      font-size: 11px;
      padding: 3px 8px;
      border-radius: 999px;
      color: var(--accent);
      border: 1px solid rgba(56, 189, 248, 0.35);
      background: rgba(56, 189, 248, 0.08);
    }
    .actions { display: flex; align-items: center; gap: 10px; }
    .ghost-btn, header a {
      color: var(--text);
      text-decoration: none;
      font-size: 13px;
      padding: 7px 12px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: rgba(255, 255, 255, 0.03);
      cursor: pointer;
    }
    .ghost-btn:hover, header a:hover { border-color: var(--accent); }
    #log {
      position: relative;
      z-index: 1;
      flex: 1;
      overflow-y: auto;
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      max-width: 980px;
      width: 100%;
      margin: 0 auto;
    }
    .msg {
      padding: 13px 16px;
      border-radius: 14px;
      line-height: 1.55;
      max-width: 88%;
      word-wrap: break-word;
      animation: popIn 0.18s ease-out;
    }
    @keyframes popIn {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .msg.user {
      align-self: flex-end;
      background: var(--user);
      color: #fff;
      white-space: pre-wrap;
      box-shadow: 0 8px 24px rgba(37, 99, 235, 0.3);
    }
    .msg.ai {
      align-self: flex-start;
      background: var(--card);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
    }
    .msg.ai p:first-child { margin-top: 0; }
    .msg.ai p:last-child { margin-bottom: 0; }
    .code-wrap {
      position: relative;
      margin: 12px 0;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid var(--border);
      background: #090d16;
    }
    .code-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 7px 12px;
      background: rgba(255, 255, 255, 0.04);
      font-size: 12px;
      color: var(--muted);
      border-bottom: 1px solid var(--border);
    }
    .copy-btn {
      background: rgba(56, 189, 248, 0.14);
      color: #e0f2fe;
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 7px;
      padding: 4px 10px;
      font-size: 12px;
      cursor: pointer;
    }
    .copy-btn:hover { background: rgba(56, 189, 248, 0.25); }
    pre { margin: 0; overflow-x: auto; }
    pre code { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 13px; }
    form {
      position: relative;
      z-index: 2;
      display: flex;
      gap: 10px;
      padding: 14px 20px;
      background: var(--panel);
      backdrop-filter: blur(14px);
      border-top: 1px solid var(--border);
      max-width: 980px;
      width: 100%;
      margin: 0 auto;
    }
    input {
      flex: 1;
      padding: 13px 15px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: rgba(11, 15, 25, 0.9);
      color: var(--text);
      font-size: 15px;
      outline: none;
    }
    input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.16);
    }
    button[type="submit"] {
      padding: 13px 20px;
      border-radius: 12px;
      border: 0;
      background: var(--user);
      color: #fff;
      font-weight: 700;
      cursor: pointer;
    }
  </style>
</head>
<body>
  <div class="fx-layer">
    <div class="fx-grid"></div>
    <canvas id="particles"></canvas>
  </div>
  <header>
    <div class="brand-wrap">
      <h1 class="brand-title hdr-logo">Lazer AI</h1>
      <span class="badge">LIVE</span>
    </div>
    <div class="actions">
      <button type="button" class="ghost-btn" id="clearBtn">Clear</button>
      <a href="/logout">Ieși</a>
    </div>
  </header>
  <div id="log"></div>
  <form id="f">
    <input id="m" autocomplete="off" placeholder="Scrie un mesaj pentru Lazer AI..." required>
    <button type="submit">Trimite</button>
  </form>

  <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/highlight.min.js"></script>
  <script>
    const canvas = document.getElementById("particles");
    const ctx = canvas.getContext("2d");
    let dots = [];
    function resizeCanvas() {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
      dots = Array.from({ length: 42 }, () => ({
        x: Math.random() * canvas.width,
        y: Math.random() * canvas.height,
        r: Math.random() * 1.8 + 0.6,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        a: Math.random() * 0.55 + 0.15
      }));
    }
    window.addEventListener("resize", resizeCanvas);
    resizeCanvas();
    (function draw() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const d of dots) {
        d.x = (d.x + d.vx + canvas.width) % canvas.width;
        d.y = (d.y + d.vy + canvas.height) % canvas.height;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(56, 189, 248, ${d.a})`;
        ctx.fill();
      }
      requestAnimationFrame(draw);
    })();

    const log = document.getElementById("log");
    const f = document.getElementById("f");
    const m = document.getElementById("m");
    const clearBtn = document.getElementById("clearBtn");

    clearBtn.onclick = () => { log.innerHTML = ""; };

    function addUserMsg(text) {
      const d = document.createElement("div");
      d.className = "msg user";
      d.textContent = text;
      log.appendChild(d);
      log.scrollTop = log.scrollHeight;
    }

    function enhanceCodeBlocks(container) {
      container.querySelectorAll("pre").forEach((pre) => {
        if (pre.parentElement.classList.contains("code-wrap")) return;
        const code = pre.querySelector("code");
        const lang = (code?.className.match(/language-([\\w-]+)/) || [])[1] || "code";

        const wrap = document.createElement("div");
        wrap.className = "code-wrap";

        const bar = document.createElement("div");
        bar.className = "code-bar";

        const label = document.createElement("span");
        label.textContent = lang;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "copy-btn";
        btn.textContent = "Copy";
        btn.onclick = async () => {
          await navigator.clipboard.writeText(code ? code.innerText : pre.innerText);
          btn.textContent = "Copied!";
          setTimeout(() => (btn.textContent = "Copy"), 1500);
        };

        bar.append(label, btn);
        pre.parentNode.insertBefore(wrap, pre);
        wrap.append(bar, pre);
        if (code) hljs.highlightElement(code);
      });
    }

    function addAiMsg(markdownText) {
      const d = document.createElement("div");
      d.className = "msg ai";
      d.innerHTML = marked.parse(markdownText || "");
      enhanceCodeBlocks(d);
      log.appendChild(d);
      log.scrollTop = log.scrollHeight;
      return d;
    }

    f.onsubmit = async (e) => {
      e.preventDefault();
      const text = m.value.trim();
      if (!text) return;
      m.value = "";
      addUserMsg(text);
      const thinking = addAiMsg("_Se gândește..._");

      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text })
        });
        const data = await res.json();
        thinking.remove();
        addAiMsg(data.reply || ("Eroare: " + (data.error || res.status)));
      } catch (err) {
        thinking.remove();
        addAiMsg("Eroare de rețea: " + err.message);
      }
    };
  </script>
</body>
</html>"""

@app.route("/")
def index():
    return redirect("/chat" if session.get("auth") else "/login")

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("password") == APP_PASSWORD:
            session["auth"] = True
            session["sid"] = secrets.token_hex(16)
            return redirect("/chat")
        error = "Parolă greșită."
    return render_template_string(LOGIN_HTML, error=error)

@app.route("/logout")
def logout():
    sid = session.pop("sid", None)
    if sid:
        chats.pop(sid, None)
    session.clear()
    return redirect("/login")

@app.route("/chat")
def chat_page():
    if not session.get("auth"):
        return redirect("/login")
    return render_template_string(CHAT_HTML)

@app.route("/api/chat", methods=["POST"])
def api_chat():
    if not session.get("auth"):
        return {"error": "Neautorizat"}, 401
    if not client:
        return {"error": "Lipșește GEMINI_API_KEY"}, 500
    data = request.get_json(silent=True) or {}
    text = (data.get("message") or "").strip()
    if not text:
        return {"error": "Mesaj gol"}, 400
    try:
        sid = session["sid"]
        if sid not in chats:
            chats[sid] = client.chats.create(
                model=MODEL_NAME,
                config={"system_instruction": "Răspunde întotdeauna în limba română."},
            )
        resp = chats[sid].send_message(text)
        return {"reply": resp.text}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}, 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

@app.route("/")
def index():
    return redirect("/chat" if session.get("auth") else "/login")


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("password") == APP_PASSWORD:
            session["auth"] = True
            return redirect("/chat")
        error = "Parolă greșită."
    return render_template_string(LOGIN_HTML, error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.route("/chat")
def chat_page():
    if not session.get("auth"):
        return redirect("/login")
    return render_template_string(CHAT_HTML)


@app.route("/api/history")
def api_history():
    if not session.get("auth"):
        return {"error": "Neautorizat"}, 401
    return history


@app.route("/api/clear", methods=["POST"])
def api_clear():
    if not session.get("auth"):
        return {"error": "Neautorizat"}, 401
    history.clear()
    save_history(history)
    return {"ok": True}


@app.route("/api/chat", methods=["POST"])
def api_chat():
    if not session.get("auth"):
        return {"error": "Neautorizat"}, 401
    if not client:
        return {"error": "Lipsește GEMINI_API_KEY"}, 500

    data = request.get_json(silent=True) or {}
    text = (data.get("message") or "").strip()
    img_b64 = data.get("image_b64")
    mime_type = data.get("mime_type") or "image/png"

    if not text and not img_b64:
        return {"error": "Mesaj gol"}, 400

    words = text.lower()
    trigger_words = [
        "/img", "generează o poză", "genereaza o poza", "genereaza o imagine", "generează o imagine",
        "fa-mi o poza", "fa mi o poza", "fa o poza", "fa-mi o imagine", "fa mi o imagine",
        "creeaza o poza", "creeaza o imagine", "trimite-mi o poza cu", "trimite mi o poza cu",
        "poti sa-mi trimiti o poza cu", "poti sa mi trimiti o poza cu", "poti sa-mi faci o poza cu",
        "poti sa mi faci o poza cu", "deseneaza o", "deseneaza un", "desenează un", "desenează o",
    ]

    is_image_request = False
    prompt_for_image = text
    for tw in trigger_words:
        if tw in words:
            is_image_request = True
            clean_text = text
            if clean_text.lower().startswith("/img "):
                prompt_for_image = clean_text[5:].strip()
            else:
                for prefix in trigger_words:
                    if prefix != "/img" and clean_text.lower().startswith(prefix):
                        clean_text = clean_text[len(prefix):].strip()
                for conn in ["cu ", "un ", "o ", "despre ", "care sa fie "]:
                    if clean_text.lower().startswith(conn):
                        clean_text = clean_text[len(conn):].strip()
                prompt_for_image = clean_text
            break

    if is_image_request and prompt_for_image and not img_b64:
        history.append({"role": "user", "text": text, "image": None})
        save_history(history)
        try:
            data_url = generate_image_data_url(prompt_for_image)
            reply = f"Imagine generată pentru: *{prompt_for_image}*"
            history.append({"role": "ai", "text": reply, "image": data_url})
            save_history(history)
            return {"reply": reply, "image": data_url}
        except Exception as e:
            return {"error": f"{type(e).__name__}: {e}"}, 500

    img_data_url = f"data:{mime_type};base64,{img_b64}" if img_b64 else None
    history.append({"role": "user", "text": text, "image": img_data_url})
    save_history(history)

    try:
        contents = []
        for item in history[-12:-1]:
            if item.get("text"):
                role_label = "Utilizator" if item["role"] == "user" else "Asistent"
                contents.append(f"{role_label}: {item['text']}")

        prompt_parts = []
        if contents:
            prompt_parts.append("Context anterior:\n" + "\n".join(contents) + "\n\nMesaj nou:")
        if text:
            prompt_parts.append(text)
        else:
            prompt_parts.append("Descrie și analizează această imagine în română.")

        if img_b64:
            img_bytes = base64.b64decode(img_b64)
            prompt_parts.append(types.Part.from_bytes(data=img_bytes, mime_type=mime_type))

        resp = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt_parts,
            config={"system_instruction": "Răspunde întotdeauna în limba română."},
        )
        reply = resp.text or "(Răspuns gol)"
        history.append({"role": "ai", "text": reply, "image": None})
        save_history(history)
        return {"reply": reply}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}, 500


@app.route("/api/image", methods=["POST"])
def api_image():
    if not session.get("auth"):
        return {"error": "Neautorizat"}, 401
    if not client:
        return {"error": "Lipsește GEMINI_API_KEY"}, 500

    data = request.get_json(silent=True) or {}
    prompt = (data.get("prompt") or "").strip()
    if not prompt:
        return {"error": "Scrie ce poză vrei după /img"}, 400

    history.append({"role": "user", "text": f"/img {prompt}", "image": None})
    save_history(history)

    try:
        data_url = generate_image_data_url(prompt)
        reply = f"Imagine generată pentru: *{prompt}*"
        history.append({"role": "ai", "text": reply, "image": data_url})
        save_history(history)
        return {"reply": reply, "image": data_url}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}, 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
