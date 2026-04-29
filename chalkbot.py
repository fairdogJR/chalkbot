import subprocess, os, sys, uuid, glob, json
from datetime import datetime
from flask import Flask, request, jsonify, send_file, render_template_string, Response
try:
    import anthropic as _anthropic
    _ANTHROPIC_OK = True
except ImportError:
    _ANTHROPIC_OK = False

app = Flask(__name__)
SCENES_DIR = "/home/tim/chalkbot/scenes"
MEDIA_DIR  = "/home/tim/chalkbot/media"
SLATES_DIR = "/home/tim/chalkbot/slates"

# Resolve manim from the same Python environment running this server
_manim_candidate = os.path.join(os.path.dirname(sys.executable), 'manim')
MANIM = _manim_candidate if os.path.exists(_manim_candidate) else 'manim'
for d in [SCENES_DIR, MEDIA_DIR, SLATES_DIR]:
    os.makedirs(d, exist_ok=True)

def load_session():
    path = os.path.join(SLATES_DIR, "_current.json")
    if os.path.exists(path):
        with open(path) as f: return json.load(f)
    return []

def save_session(session):
    path = os.path.join(SLATES_DIR, "_current.json")
    with open(path, 'w') as f: json.dump(session, f, indent=2)

def list_slates():
    slates = []
    for fn in sorted(glob.glob(os.path.join(SLATES_DIR, "*.json"))):
        if os.path.basename(fn) == "_current.json": continue
        with open(fn) as f: data = json.load(f)
        slates.append({
            "filename": os.path.basename(fn),
            "name":     data.get("name", "Untitled"),
            "created":  data.get("created", ""),
            "clips":    len(data.get("clips", [])),
        })
    return slates

HTML = r"""
<!DOCTYPE html>
<html>
<head>
<title>Chalkbot v1.0</title>
<style>
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --bg:     #0d0d0d;
  --bg2:    #1a1a1a;
  --bg3:    #222;
  --border: #2e2e2e;
  --yellow: #f0c040;
  --yellow2:#ffd060;
  --gray:   #888;
  --light:  #e0e0e0;
  --red:    #f06040;
  --green:  #40c080;
}
body { background: var(--bg); color: var(--light); font-family: monospace; }

header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 14px 28px; border-bottom: 1px solid var(--border);
  background: #0a0a0a; position: sticky; top: 0; z-index: 100;
}
.logo { display: flex; align-items: center; gap: 12px; }
.logo-icon {
  width: 36px; height: 28px; background: #1a3a1a;
  border-radius: 4px; border: 1.5px solid #2a5a2a;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 0 8px #1a3a1a88;
}
.logo-icon svg { width: 22px; height: 18px; }
.logo-name { color: var(--yellow); font-size: 22px; font-weight: bold; letter-spacing: 1px; }
.logo-tagline { color: var(--gray); font-size: 11px; margin-top: 1px; }
.header-right { display: flex; align-items: center; gap: 18px; }
.author { color: var(--gray); font-size: 12px; }
.version {
  background: var(--bg3); color: var(--yellow);
  border: 1px solid var(--border); border-radius: 4px;
  padding: 2px 8px; font-size: 11px;
}
.help-btn {
  width: 26px; height: 26px; border-radius: 50%;
  background: var(--bg3); border: 1px solid var(--border);
  color: var(--gray); cursor: pointer; font-size: 14px; font-weight: bold;
  display: flex; align-items: center; justify-content: center;
  transition: all .2s;
}
.help-btn:hover { border-color: var(--yellow); color: var(--yellow); transform: scale(1.1); }

main { display: flex; min-height: calc(100vh - 57px); }
.panel-left  { flex: 1; padding: 24px 28px; border-right: 1px solid var(--border); min-width: 0; }
.panel-right { width: 320px; padding: 20px; flex-shrink: 0; }

label { font-size: 12px; color: var(--gray); display: block; margin-bottom: 5px; margin-top: 16px; }
label:first-child { margin-top: 0; }

textarea {
  width: 100%; height: 280px; background: var(--bg2); color: var(--light);
  border: 1px solid var(--border); border-radius: 6px; padding: 12px;
  font-family: monospace; font-size: 12px; resize: vertical; transition: border-color .2s;
}
textarea:focus { outline: none; border-color: #444; }
textarea:hover { border-color: #3a3a3a; }

input[type=text] {
  background: var(--bg2); color: var(--light); border: 1px solid var(--border);
  border-radius: 6px; padding: 7px 11px; font-family: monospace;
  font-size: 13px; width: 100%; transition: border-color .2s;
}
input[type=text]:hover { border-color: #3a3a3a; }
input[type=text]:focus { outline: none; border-color: #555; }

select {
  background: var(--bg2); color: var(--light); border: 1px solid var(--border);
  border-radius: 6px; padding: 7px 11px; font-size: 13px;
  width: 100%; transition: border-color .2s; cursor: pointer;
}
select:hover { border-color: #3a3a3a; }

.btn {
  border: none; border-radius: 6px; padding: 9px 20px;
  font-size: 13px; font-weight: bold; cursor: pointer;
  transition: all .2s; white-space: nowrap; font-family: monospace;
}
.btn-primary { background: var(--yellow); color: #0d0d0d; }
.btn-primary:hover { background: var(--yellow2); transform: translateY(-1px); box-shadow: 0 4px 12px #f0c04044; }
.btn-primary:active { transform: translateY(0); }
.btn-sec { background: var(--bg3); color: var(--yellow); border: 1px solid var(--border); }
.btn-sec:hover { border-color: var(--yellow); background: #f0c04011; transform: translateY(-1px); }
.btn-danger { background: var(--bg3); color: var(--red); border: 1px solid var(--border); }
.btn-danger:hover { border-color: var(--red); background: #f0604011; }
.btn-sm { padding: 4px 10px; font-size: 11px; border-radius: 4px; }

/* ── Agent panel ── */
.agent-panel {
  background: #111; border: 1px solid #2a2a2a;
  border-radius: 8px; padding: 16px 18px; margin-bottom: 22px;
}
.agent-header {
  display: flex; align-items: center; gap: 10px; margin-bottom: 12px;
}
.agent-header h2 { margin: 0; color: var(--yellow); font-size: 12px; letter-spacing: 1px; }
.agent-badge {
  background: #1a2a1a; color: var(--green); border: 1px solid #2a4a2a;
  font-size: 10px; padding: 1px 7px; border-radius: 10px; letter-spacing: .5px;
}
.agent-prompt {
  width: 100%; height: 72px; background: var(--bg2); color: var(--light);
  border: 1px solid var(--border); border-radius: 6px; padding: 10px 12px;
  font-family: monospace; font-size: 13px; resize: none; transition: border-color .2s;
  line-height: 1.5;
}
.agent-prompt:focus { outline: none; border-color: #444; }
.agent-prompt::placeholder { color: #3a3a3a; }
.agent-controls {
  display: flex; gap: 8px; align-items: center; margin-top: 10px; flex-wrap: wrap;
}
.agent-controls select { flex: 1; min-width: 110px; font-size: 12px; padding: 6px 10px; }
#agent-btn { min-width: 110px; }
#agent-status { font-size: 12px; color: var(--gray); margin-top: 8px; min-height: 16px; }
#agent-status.err { color: var(--red); }

.row { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; margin-top: 14px; }
.col { display: flex; flex-direction: column; }
.col-grow { flex: 1; min-width: 140px; }

.code-header {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 5px; margin-top: 0;
}
.code-header label { margin: 0; }

#status { margin-top: 14px; font-size: 13px; min-height: 20px; color: var(--yellow); display: flex; align-items: center; gap: 8px; }
#status.err { color: var(--red); }

@keyframes spin { to { transform: rotate(360deg); } }
.spinner {
  display: inline-block; width: 13px; height: 13px;
  border: 2px solid #333; border-top-color: var(--yellow);
  border-radius: 50%; animation: spin .7s linear infinite; flex-shrink: 0;
}
.btn-primary:disabled {
  opacity: .55; cursor: not-allowed;
  transform: none !important; box-shadow: none !important;
}
#preview { margin-top: 18px; }
video { width: 100%; border-radius: 8px; background: #000; display: block; }
.video-wrap { position: relative; }
.dl-btn {
  position: absolute; top: 10px; right: 10px;
  background: #000a; color: var(--yellow); border: 1px solid var(--yellow);
  border-radius: 5px; padding: 5px 12px; font-size: 12px; cursor: pointer;
  font-family: monospace; transition: all .2s; text-decoration: none;
}
.dl-btn:hover { background: var(--yellow); color: #000; }

hr { border: none; border-top: 1px solid var(--border); margin: 24px 0; }
h2 { color: var(--gray); font-size: 13px; letter-spacing: 1px; text-transform: uppercase; margin-bottom: 12px; }

.clip-row {
  display: flex; align-items: center; gap: 8px;
  background: var(--bg2); border: 1px solid var(--border);
  border-radius: 6px; padding: 9px 12px; margin-bottom: 6px;
  transition: all .2s; cursor: pointer;
}
.clip-row:hover { border-color: var(--yellow); background: #1e1e1e; }
.clip-row.active { border-color: var(--yellow); background: #1e1e1e; }
.clip-num   { color: #444; font-size: 11px; min-width: 18px; flex-shrink: 0; }
.clip-scene { color: var(--yellow); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 160px; flex-shrink: 0; }
.clip-dur   { color: #555; font-size: 11px; white-space: nowrap; flex-shrink: 0; }
.clip-label { flex: 1; min-width: 0; }
.clip-label input { font-size: 12px; padding: 4px 8px; }
.clip-actions { display: flex; gap: 4px; flex-shrink: 0; }

.ic-btn {
  background: var(--bg3); border: 1px solid var(--border); color: var(--gray);
  border-radius: 4px; padding: 3px 8px; cursor: pointer; font-size: 11px;
  font-family: monospace; transition: all .15s; text-decoration: none; display: inline-block;
}
.ic-btn:hover { color: var(--yellow); border-color: var(--yellow); }
.ic-btn.del:hover { color: var(--red); border-color: var(--red); }
.empty-state { color: #444; font-size: 13px; padding: 12px 0; }

.slate-input-row { display: flex; gap: 8px; margin-bottom: 14px; }
.slate-input-row input { flex: 1; }
.slate-card {
  background: var(--bg2); border: 1px solid var(--border);
  border-radius: 7px; padding: 12px 14px; margin-bottom: 8px;
  transition: all .2s;
}
.slate-card:hover { border-color: #3a3a3a; background: #1e1e1e; }
.slate-card-name  { color: var(--yellow); font-size: 13px; margin-bottom: 4px; }
.slate-card-meta  { color: #555; font-size: 11px; }
.slate-card-clips { color: #444; font-size: 11px; margin-top: 2px; }
.slate-actions { display: flex; gap: 6px; margin-top: 10px; }
.slate-actions .ic-btn { flex: 1; text-align: center; }
.no-slates { color: #444; font-size: 12px; padding: 8px 0; }

#edl-out {
  background: var(--bg2); border: 1px solid var(--border); border-radius: 6px;
  padding: 12px; font-size: 10px; color: #6f6; white-space: pre;
  overflow-x: auto; margin-top: 12px; display: none;
  max-height: 200px; overflow-y: auto;
}

.modal-bg {
  display: none; position: fixed; inset: 0;
  background: #000c; z-index: 200; align-items: center; justify-content: center;
}
.modal-bg.open { display: flex; }
.modal {
  background: #141414; border: 1px solid #333; border-radius: 10px;
  padding: 28px 32px; max-width: 520px; width: 90%; position: relative;
}
.modal h3 { color: var(--yellow); font-size: 18px; margin-bottom: 16px; }
.modal p  { color: var(--gray); font-size: 13px; line-height: 1.7; margin-bottom: 10px; }
.modal kbd {
  background: var(--bg3); border: 1px solid #444; border-radius: 3px;
  padding: 1px 6px; font-size: 11px; color: var(--light);
}
.modal-close {
  position: absolute; top: 14px; right: 16px;
  background: none; border: none; color: var(--gray);
  font-size: 20px; cursor: pointer; transition: color .2s;
}
.modal-close:hover { color: var(--yellow); }

[data-tip] { position: relative; }
[data-tip]:hover::after {
  content: attr(data-tip);
  position: absolute; bottom: calc(100% + 6px); left: 50%; transform: translateX(-50%);
  background: #222; border: 1px solid #333; color: var(--light);
  font-size: 11px; white-space: nowrap; padding: 4px 8px; border-radius: 4px;
  pointer-events: none; z-index: 50;
}
</style>
</head>
<body>

<div class="modal-bg" id="help-modal" onclick="if(event.target===this)closeHelp()">
  <div class="modal">
    <button class="modal-close" onclick="closeHelp()">✕</button>
    <h3>⚡ Chalkbot Help</h3>
    <p><b style="color:var(--light)">Agent:</b> Describe what you want to explain in plain English. Choose a visual theme, pacing, and detail level, then hit Generate. Claude Opus 4.7 writes the Manim code directly into the editor.</p>
    <p><b style="color:var(--light)">Slate code:</b> Paste or generate a Manim Python scene. Classes auto-detect — pick one from the dropdown. Add a section label, choose quality, hit Render.</p>
    <p><b style="color:var(--light)">Storyboard:</b> Each rendered clip appears below. Click any row to load its code back into the editor. Hover to reveal Play, Download, Delete.</p>
    <p><b style="color:var(--light)">Slates:</b> A Slate saves the entire session including all code. Load a Slate to restore storyboard and auto-load the first clip's code.</p>
    <p><b style="color:var(--light)">DaVinci Export:</b> Exports an EDL with named sections and timecodes. Import via <kbd>File → Import Timeline → EDL</kbd>.</p>
    <p><b style="color:var(--light)">Quality:</b> Low = fast iteration. High = final render.</p>
  </div>
</div>

<header>
  <div class="logo">
    <div class="logo-icon">
      <svg viewBox="0 0 22 18" fill="none" xmlns="http://www.w3.org/2000/svg">
        <rect x="1" y="1" width="20" height="14" rx="2" fill="#1a3a1a" stroke="#3a7a3a" stroke-width="1"/>
        <line x1="3"  y1="11" x2="8"  y2="6"  stroke="#c8e8c8" stroke-width="1.5" stroke-linecap="round"/>
        <line x1="8"  y1="6"  x2="12" y2="9"  stroke="#c8e8c8" stroke-width="1.5" stroke-linecap="round"/>
        <line x1="12" y1="9"  x2="17" y2="4"  stroke="#c8e8c8" stroke-width="1.5" stroke-linecap="round"/>
        <rect x="7" y="14" width="8" height="2" rx="1" fill="#3a5a3a"/>
        <rect x="10" y="16" width="2" height="2" rx="0.5" fill="#3a5a3a"/>
      </svg>
    </div>
    <div>
      <div class="logo-name">Chalkbot</div>
      <div class="logo-tagline">Signal Integrity Explainer · Manim Render Server</div>
    </div>
  </div>
  <div class="header-right">
    <span class="author">Tim Fairfield</span>
    <span class="version">v1.0</span>
    <button class="help-btn" onclick="openHelp()" data-tip="Help">?</button>
  </div>
</header>

<main>
  <div class="panel-left">

    <div class="agent-panel">
      <div class="agent-header">
        <h2>AGENT</h2>
        <span class="agent-badge">Claude Opus 4.7</span>
      </div>
      <textarea id="agent-prompt" class="agent-prompt"
        placeholder="Describe what you want to explain — e.g. &quot;PAM4 eye diagram showing how noise closes the eye&quot;"></textarea>
      <div class="agent-controls">
        <select id="agent-theme" data-tip="Visual style">
          <option value="chalk">Chalk (default)</option>
          <option value="blueprint">Blueprint</option>
          <option value="oscilloscope">Oscilloscope</option>
        </select>
        <select id="agent-pace" data-tip="Animation speed">
          <option value="deliberate">Deliberate</option>
          <option value="snappy">Snappy</option>
        </select>
        <select id="agent-detail" data-tip="Level of detail">
          <option value="overview">Overview</option>
          <option value="detailed">Detailed</option>
        </select>
        <button id="agent-btn" class="btn btn-primary" onclick="doGenerate()">⚡ Generate</button>
      </div>
      <div id="agent-status"></div>
    </div>

    <div class="code-header">
      <label>Slate code:</label>
      <button class="btn btn-danger btn-sm" onclick="clearCode()" data-tip="Clear code editor">✕ Clear code</button>
    </div>
    <textarea id="code" placeholder="from manim import *

class MyScene(Scene):
    def construct(self):
        ..."></textarea>

    <div class="row">
      <div class="col col-grow">
        <label>Scene class:</label>
        <select id="scene" data-tip="Auto-detected from pasted code">
          <option value="">— paste code above —</option>
        </select>
      </div>
      <div class="col col-grow">
        <label>Section label:</label>
        <input type="text" id="section-label" placeholder="e.g. PAM4 Eye Diagram">
      </div>
      <div class="col" style="min-width:120px">
        <label>Quality:</label>
        <select id="quality" data-tip="Low = fast, High = final">
          <option value="l">Low  (fast)</option>
          <option value="m">Medium</option>
          <option value="h">High</option>
        </select>
      </div>
      <button id="render-btn" class="btn btn-primary" onclick="doRender()" data-tip="Render and add to storyboard">▶ Render</button>
    </div>

    <div id="status"></div>
    <div id="preview"></div>

    <hr>
    <h2>Storyboard</h2>
    <div id="storyboard"></div>

    <div class="row" style="margin-top:16px">
      <button class="btn btn-sec"    onclick="exportEDL()"    data-tip="Download EDL for DaVinci Resolve">⬇ Export DaVinci EDL</button>
      <button class="btn btn-danger" onclick="clearSession()" data-tip="Clear current storyboard">✕ Clear Storyboard</button>
    </div>
    <pre id="edl-out"></pre>

  </div>

  <div class="panel-right">
    <h2>Slates</h2>
    <div class="slate-input-row">
      <input type="text" id="slate-name" placeholder="Slate name…">
      <button class="btn btn-sec btn-sm" onclick="saveSlate()" data-tip="Save current storyboard as a Slate">Save</button>
    </div>
    <div id="slate-list"></div>
  </div>
</main>

<script>
// ── Scene auto-detect ────────────────────────────────────────────────────────
document.getElementById('code').addEventListener('input', function() {
  const matches = [...this.value.matchAll(/^class\s+(\w+)\s*\(/gm)];
  const sel = document.getElementById('scene');
  if (!matches.length) {
    sel.innerHTML = '<option value="">— no classes found —</option>';
    return;
  }
  sel.innerHTML = matches.map(m => `<option value="${m[1]}">${m[1]}</option>`).join('');
  const lbl = document.getElementById('section-label');
  if (!lbl.value) lbl.value = matches[0][1].replace(/([A-Z])/g,' $1').trim();
});

// ── Clear code ───────────────────────────────────────────────────────────────
function clearCode() {
  document.getElementById('code').value = '';
  document.getElementById('scene').innerHTML = '<option value="">— paste code above —</option>';
  document.getElementById('section-label').value = '';
}

// ── Load clip code into editor ────────────────────────────────────────────────
let activeClipIdx = -1;
let sessionClips  = [];

function loadClipCode(idx) {
  const clip = sessionClips[idx];
  if (!clip) return;
  activeClipIdx = idx;
  const ta = document.getElementById('code');
  ta.value = clip.code || '';
  ta.dispatchEvent(new Event('input'));
  const sel = document.getElementById('scene');
  for (let o of sel.options) {
    if (o.value === clip.scene) { o.selected = true; break; }
  }
  document.getElementById('section-label').value = clip.label || '';
  document.querySelectorAll('.clip-row').forEach((r,i) => {
    r.classList.toggle('active', i === idx);
  });
  ta.scrollIntoView({ behavior: 'smooth' });
}

// ── Render ───────────────────────────────────────────────────────────────────
async function doRender() {
  const code    = document.getElementById('code').value;
  const scene   = document.getElementById('scene').value;
  const quality = document.getElementById('quality').value;
  const label   = document.getElementById('section-label').value || scene;
  const status  = document.getElementById('status');
  const preview = document.getElementById('preview');
  const btn     = document.getElementById('render-btn');

  if (!scene) { status.innerHTML = '⚠ Select a scene class first'; return; }

  btn.disabled = true;
  status.className = '';
  status.innerHTML = '<span class="spinner"></span> Rendering…';
  preview.innerHTML = '';

  let data;
  try {
    const res = await fetch('/render', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code, scene, quality, label })
    });
    data = await res.json();
  } catch (e) {
    status.className = 'err';
    status.innerHTML = '❌ Network error: ' + e.message;
    btn.disabled = false;
    return;
  }

  btn.disabled = false;
  if (data.error) {
    status.className = 'err';
    status.innerHTML = '❌ ' + escHtml(data.error);
    return;
  }
  status.className = '';
  status.innerHTML = `✅ Done — ${data.duration}s`;
  preview.innerHTML = `
    <div class="video-wrap">
      <video controls autoplay src="/video/${escHtml(data.filename)}"></video>
      <a class="dl-btn" href="/video/${escHtml(data.filename)}" download="${escHtml(data.filename)}" data-tip="Download MP4">⬇ Download</a>
    </div>`;
  await loadStoryboard();
}

// ── HTML escape utility ──────────────────────────────────────────────────────
function escHtml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

// ── Storyboard ───────────────────────────────────────────────────────────────
async function loadStoryboard(autoLoadIdx = -1) {
  const res = await fetch('/session');
  sessionClips = await res.json();
  const sb  = document.getElementById('storyboard');

  if (!sessionClips.length) {
    sb.innerHTML = '<p class="empty-state">No clips yet — render something above.</p>';
    return;
  }

  sb.innerHTML = sessionClips.map((clip, i) => `
    <div class="clip-row${i === activeClipIdx ? ' active' : ''}"
         onclick="loadClipCode(${i})">
      <span class="clip-actions" onclick="event.stopPropagation()">
        <button class="ic-btn" onclick="playClip(${i})" data-tip="Preview">▶</button>
        <a class="ic-btn" href="/video/${escHtml(clip.filename)}" download="${escHtml(clip.filename)}" data-tip="Download">⬇</a>
        <button class="ic-btn del" onclick="deleteClip(${i})" data-tip="Remove">✕</button>
      </span>
      <span class="clip-num">${i+1}</span>
      <span class="clip-scene">${escHtml(clip.scene)}</span>
      <span class="clip-dur">${escHtml(clip.duration)}s</span>
      <span class="clip-label">
        <input type="text" value="${escHtml(clip.label)}" placeholder="Section label"
          onclick="event.stopPropagation()"
          onchange="updateLabel(${i}, this.value)">
      </span>
    </div>`).join('');

  if (autoLoadIdx >= 0 && autoLoadIdx < sessionClips.length) {
    loadClipCode(autoLoadIdx);
  }
}

async function updateLabel(idx, label) {
  await fetch('/session/label', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ idx, label })
  });
}

async function deleteClip(idx) {
  if (activeClipIdx === idx) activeClipIdx = -1;
  await fetch('/session/delete', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ idx })
  });
  await loadStoryboard();
}

async function clearSession() {
  if (!confirm('Clear all clips from current storyboard?')) return;
  activeClipIdx = -1;
  await fetch('/session/clear', { method: 'POST' });
  await loadStoryboard();
  document.getElementById('edl-out').style.display = 'none';
}

function playClip(idx) {
  const clip    = sessionClips[idx];
  if (!clip) return;
  const fn      = escHtml(clip.filename);
  const preview = document.getElementById('preview');
  preview.innerHTML = `
    <div class="video-wrap">
      <video controls autoplay src="/video/${fn}"></video>
      <a class="dl-btn" href="/video/${fn}" download="${fn}" data-tip="Download">⬇ Download</a>
    </div>`;
  preview.scrollIntoView({ behavior: 'smooth' });
}

// ── EDL Export ───────────────────────────────────────────────────────────────
async function exportEDL() {
  const res  = await fetch('/export/edl');
  const text = await res.text();
  const out  = document.getElementById('edl-out');
  out.textContent = text;
  out.style.display = 'block';
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
  a.download = 'chalkbot_session.edl';
  a.click();
}

// ── Slates ───────────────────────────────────────────────────────────────────
async function saveSlate() {
  const name = document.getElementById('slate-name').value.trim();
  if (!name) { alert('Enter a slate name first'); return; }
  await fetch('/slates/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name })
  });
  document.getElementById('slate-name').value = '';
  await loadSlates();
}

async function loadSlates() {
  const res    = await fetch('/slates');
  const slates = await res.json();
  const el     = document.getElementById('slate-list');
  if (!slates.length) {
    el.innerHTML = '<p class="no-slates">No slates saved yet.</p>';
    return;
  }
  el.innerHTML = [...slates].reverse().map(s => `
    <div class="slate-card">
      <div class="slate-card-name">${escHtml(s.name)}</div>
      <div class="slate-card-meta">${escHtml(s.created)}</div>
      <div class="slate-card-clips">${s.clips} clip${s.clips !== 1 ? 's' : ''}</div>
      <div class="slate-actions">
        <button class="ic-btn" onclick="loadSlate('${s.filename}')" data-tip="Load this slate">⬆ Load</button>
        <button class="ic-btn del" onclick="deleteSlate('${s.filename}')" data-tip="Delete this slate">✕ Delete</button>
      </div>
    </div>`).join('');
}

async function loadSlate(filename) {
  if (!confirm('Load this slate? Current storyboard will be replaced.')) return;
  const res  = await fetch('/slates/load', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename })
  });
  const data = await res.json();
  if (data.error) { alert('Error: ' + data.error); return; }
  activeClipIdx = -1;
  // load storyboard and auto-load first clip code
  await loadStoryboard(0);
  document.querySelector('.panel-left').scrollIntoView({ behavior: 'smooth' });
}

async function deleteSlate(filename) {
  if (!confirm('Delete this slate permanently?')) return;
  await fetch('/slates/delete', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename })
  });
  await loadSlates();
}

// ── Agent generate ───────────────────────────────────────────────────────────
async function doGenerate() {
  const prompt = document.getElementById('agent-prompt').value.trim();
  if (!prompt) { document.getElementById('agent-status').textContent = 'Enter a description first.'; return; }

  const btn    = document.getElementById('agent-btn');
  const status = document.getElementById('agent-status');
  const ta     = document.getElementById('code');

  btn.disabled  = true;
  btn.innerHTML = '<span class="spinner"></span> Generating…';
  status.className = '';
  status.innerHTML = '';
  ta.value = '';

  try {
    const res = await fetch('/agent/generate', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        prompt,
        theme:  document.getElementById('agent-theme').value,
        pace:   document.getElementById('agent-pace').value,
        detail: document.getElementById('agent-detail').value,
      })
    });

    const reader  = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';

    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += decoder.decode(value, {stream: true});
      const lines = buf.split('\n');
      buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const d = JSON.parse(line.slice(6));
        if (d.error) { status.className = 'err'; status.textContent = '❌ ' + d.error; break; }
        if (d.chunk)  ta.value += d.chunk;
      }
    }

    // Strip accidental markdown fences
    ta.value = ta.value.replace(/^```python\s*/i, '').replace(/```\s*$/,'').trim();
    ta.dispatchEvent(new Event('input'));
    status.textContent = ta.value ? '✅ Code ready — review, then hit Render.' : '';
  } catch(e) {
    status.className = 'err';
    status.textContent = '❌ ' + e.message;
  } finally {
    btn.disabled  = false;
    btn.innerHTML = '⚡ Generate';
  }
}

// ── Help ─────────────────────────────────────────────────────────────────────
function openHelp()  { document.getElementById('help-modal').classList.add('open'); }
function closeHelp() { document.getElementById('help-modal').classList.remove('open'); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeHelp(); });

// ── Init ─────────────────────────────────────────────────────────────────────
loadStoryboard();
loadSlates();
</script>
</body>
</html>
"""

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/render', methods=['POST'])
def render():
    data    = request.json
    code    = data.get('code', '')
    scene   = data.get('scene', 'MyScene')
    quality = data.get('quality', 'l')
    label   = data.get('label', scene)

    if not code.strip():
        return jsonify(error="No code provided")

    job_id  = uuid.uuid4().hex[:8]
    py_file = os.path.join(SCENES_DIR, f"{job_id}.py")
    with open(py_file, 'w') as f:
        f.write(code)

    try:
        result = subprocess.run(
            [MANIM, f'-q{quality}', '--media_dir', MEDIA_DIR, py_file, scene],
            capture_output=True, text=True, timeout=300
        )
        if result.returncode != 0:
            return jsonify(error=result.stderr[-1500:])
    except subprocess.TimeoutExpired:
        return jsonify(error="Render timed out (300s)")

    pattern = os.path.join(MEDIA_DIR, 'videos', job_id, '**', f'{scene}.mp4')
    matches = glob.glob(pattern, recursive=True)
    if not matches:
        return jsonify(error="Output MP4 not found")

    out_name = f"{job_id}_{scene}.mp4"
    out_path = os.path.join(MEDIA_DIR, out_name)
    os.rename(matches[0], out_path)

    duration = 0
    try:
        fp = subprocess.run(
            ['ffprobe','-v','error','-show_entries','format=duration',
             '-of','default=noprint_wrappers=1:nokey=1', out_path],
            capture_output=True, text=True)
        duration = round(float(fp.stdout.strip()), 2)
    except:
        pass

    session = load_session()
    session.append({
        'scene':    scene,
        'label':    label,
        'filename': out_name,
        'duration': duration,
        'job_id':   job_id,
        'code':     code,
    })
    save_session(session)
    return jsonify(filename=out_name, duration=duration)

@app.route('/video/<filename>')
def video(filename):
    path = os.path.join(MEDIA_DIR, filename)
    if not os.path.exists(path):
        return "Not found", 404
    return send_file(path, mimetype='video/mp4')

@app.route('/session')
def session_get():
    return jsonify(load_session())

@app.route('/session/label', methods=['POST'])
def session_label():
    data = request.json
    s    = load_session()
    idx  = data.get('idx', 0)
    if 0 <= idx < len(s):
        s[idx]['label'] = data.get('label', '')
        save_session(s)
    return jsonify(ok=True)

@app.route('/session/delete', methods=['POST'])
def session_delete():
    data = request.json
    s    = load_session()
    idx  = data.get('idx', 0)
    if 0 <= idx < len(s):
        s.pop(idx)
        save_session(s)
    return jsonify(ok=True)

@app.route('/session/clear', methods=['POST'])
def session_clear():
    save_session([])
    return jsonify(ok=True)

@app.route('/slates')
def slates_list():
    return jsonify(list_slates())

@app.route('/slates/save', methods=['POST'])
def slates_save():
    data     = request.json
    name     = data.get('name', 'Untitled')
    session  = load_session()
    slug     = name.lower().replace(' ', '_')[:32]
    ts       = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{slug}_{ts}.json"
    with open(os.path.join(SLATES_DIR, filename), 'w') as f:
        json.dump({
            'name':    name,
            'created': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'clips':   session,
        }, f, indent=2)
    return jsonify(ok=True, filename=filename)

@app.route('/slates/load', methods=['POST'])
def slates_load():
    data     = request.json
    filename = data.get('filename', '')
    path     = os.path.join(SLATES_DIR, filename)
    if not os.path.exists(path):
        return jsonify(error="Slate not found"), 404
    with open(path) as f:
        slate = json.load(f)
    save_session(slate.get('clips', []))
    return jsonify(ok=True)

@app.route('/slates/delete', methods=['POST'])
def slates_delete():
    data     = request.json
    filename = data.get('filename', '')
    path     = os.path.join(SLATES_DIR, filename)
    if os.path.exists(path):
        os.remove(path)
    return jsonify(ok=True)

@app.route('/export/edl')
def export_edl():
    session  = load_session()
    fps      = 24
    lines    = ["TITLE: Chalkbot Session", "FCM: NON-DROP FRAME", ""]
    tc_start = 0

    for i, clip in enumerate(session):
        dur_frames = int(clip['duration'] * fps)
        tc_end     = tc_start + dur_frames

        def tc(f):
            h = f//(fps*3600); f %= fps*3600
            m = f//(fps*60);   f %= fps*60
            s = f//fps;        r = f % fps
            return f"{h:02d}:{m:02d}:{s:02d}:{r:02d}"

        lines.append(f"{i+1:03d}  AX       V     C        "
                     f"{tc(0)} {tc(dur_frames)} {tc(tc_start)} {tc(tc_end)}")
        lines.append(f"* FROM CLIP NAME: {clip['filename']}")
        lines.append(f"* COMMENT: {clip['label']}")
        lines.append("")
        tc_start = tc_end

    return Response("\n".join(lines), mimetype='text/plain',
                    headers={"Content-Disposition":
                             "attachment; filename=chalkbot_session.edl"})

_AGENT_SYSTEM = """\
You are an expert Manim animation programmer who creates Signal Integrity explainer videos \
for Keysight Technologies engineers.

Generate complete, immediately-runnable Manim Python code. Rules:
- First line: from manim import *
- Define EXACTLY ONE Scene class with a descriptive PascalCase name matching the topic
- No imports beyond manim; no external files
- Return ONLY valid Python code — no markdown fences, no prose, no comments

Signal integrity concepts you understand: PAM4, eye diagrams, S-parameters, TDR/TDT, \
jitter, BER, impedance, insertion loss, return loss, crosstalk, FFT, eye margins, SerDes, \
PCIe, DDR, USB4, ISI, equalization, CTLE, DFE.
"""

_THEMES = {
    'chalk':        ("colors: WHITE, YELLOW (#FFD700), GREEN_E on the default Manim dark background. "
                     "Clean chalkboard aesthetic — bold strokes, clear labels."),
    'blueprint':    ("colors: BLUE_B, TEAL_B, WHITE on a very dark navy background (set background_color='#0a1628'). "
                     "Technical drafting feel with grid-like precision."),
    'oscilloscope': ("monochrome — use only '#00FF41' (bright green) for all elements on '#050505' background "
                     "(set background_color='#050505'). CRT trace aesthetic, no fills, only strokes and text."),
}
_PACES  = {
    'deliberate': "Add self.wait(1) between key steps and self.wait(0.5) after labels. Let each idea breathe.",
    'snappy':     "Minimal waits (self.wait(0.3) max). Fast FadeIn/FadeOut. Efficient, demo-ready pacing.",
}
_DETAILS = {
    'overview':  "Conceptual only — shapes, arrows, labels, no equations. Accessible to a broad audience.",
    'detailed':  "Include MathTex equations, numerical values, axis ticks. Engineer-level precision.",
}


@app.route('/agent/generate', methods=['POST'])
def agent_generate():
    if not _ANTHROPIC_OK:
        return jsonify(error="anthropic package not installed — run: pip install anthropic"), 500

    data   = request.json or {}
    prompt = data.get('prompt', '').strip()
    theme  = data.get('theme',  'chalk')
    pace   = data.get('pace',   'deliberate')
    detail = data.get('detail', 'overview')

    if not prompt:
        return jsonify(error="No prompt provided"), 400

    style_block = (
        f"THEME — {theme}: {_THEMES.get(theme, _THEMES['chalk'])}\n"
        f"PACING — {pace}: {_PACES.get(pace, _PACES['deliberate'])}\n"
        f"DETAIL — {detail}: {_DETAILS.get(detail, _DETAILS['overview'])}"
    )

    def stream():
        try:
            client = _anthropic.Anthropic()
            with client.messages.stream(
                model="claude-opus-4-7",
                max_tokens=4096,
                thinking={"type": "adaptive"},
                system=[
                    {"type": "text", "text": _AGENT_SYSTEM,
                     "cache_control": {"type": "ephemeral"}},
                    {"type": "text", "text": style_block},
                ],
                messages=[{"role": "user", "content": prompt}],
            ) as s:
                for text in s.text_stream:
                    yield f"data: {json.dumps({'chunk': text})}\n\n"
            yield 'data: {"done":true}\n\n'
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return Response(stream(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=7800, debug=False)
