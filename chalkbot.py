import subprocess, os, sys, uuid, glob, json
from datetime import datetime
from flask import Flask, request, jsonify, send_file, render_template_string, Response

app = Flask(__name__)
SCENES_DIR  = "/home/tim/chalkbot/scenes"
MEDIA_DIR   = "/home/tim/chalkbot/media"
SLATES_DIR  = "/home/tim/chalkbot/slates"
PROMPTS_DIR = "/home/tim/chalkbot/prompts"
SOUNDS_DIR  = "/home/tim/chalkbot/sounds"

# Resolve manim from the same Python environment running this server
_manim_candidate = os.path.join(os.path.dirname(sys.executable), 'manim')
MANIM = _manim_candidate if os.path.exists(_manim_candidate) else 'manim'
for d in [SCENES_DIR, MEDIA_DIR, SLATES_DIR, PROMPTS_DIR, SOUNDS_DIR]:
    os.makedirs(d, exist_ok=True)


# ── Sound effects: synthesize 3 subtle clips on demand via ffmpeg ──────────────
_SFX_RECIPES = {
    "write.mp3":  ("sine=frequency=2000:duration=0.05",
                   "afade=t=in:d=0.005,afade=t=out:st=0.02:d=0.03,volume=0.25"),
    "whoosh.mp3": ("anoisesrc=color=brown:duration=0.4",
                   "highpass=f=200,lowpass=f=1500,afade=t=in:d=0.05,afade=t=out:st=0.2:d=0.2,volume=0.2"),
    "wave.mp3":   ("sine=frequency=330:duration=1.0",
                   "tremolo=f=4,afade=t=in:d=0.2,afade=t=out:st=0.7:d=0.3,volume=0.18"),
}


def ensure_sounds():
    """Generate the 3 SFX files if missing. No-op if all present or ffmpeg missing."""
    missing = [n for n in _SFX_RECIPES if not os.path.exists(os.path.join(SOUNDS_DIR, n))]
    if not missing:
        return True
    if not subprocess.run(["which", "ffmpeg"], capture_output=True).returncode == 0:
        return False
    for name in missing:
        src, af = _SFX_RECIPES[name]
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", src, "-af", af,
             os.path.join(SOUNDS_DIR, name)],
            capture_output=True, timeout=15
        )
    return all(os.path.exists(os.path.join(SOUNDS_DIR, n)) for n in _SFX_RECIPES)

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

/* ── Prompt helper panel ── */
.ph-panel {
  background: #111; border: 1px solid #2a2a2a;
  border-radius: 8px; padding: 16px 18px; margin-bottom: 22px;
}
.ph-header { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
.ph-header h2 { margin: 0; font-size: 12px; letter-spacing: 1px; }
.ph-topic {
  width: 100%; height: 60px; background: var(--bg2); color: var(--light);
  border: 1px solid var(--border); border-radius: 6px; padding: 9px 12px;
  font-family: monospace; font-size: 13px; resize: none; transition: border-color .2s;
  line-height: 1.5;
}
.ph-topic:focus { outline: none; border-color: #444; }
.ph-topic::placeholder { color: #3a3a3a; }
.ph-controls {
  display: flex; gap: 8px; align-items: center; margin-top: 10px; flex-wrap: wrap;
}
.ph-controls select { flex: 1; min-width: 100px; font-size: 12px; padding: 6px 10px; }
.ph-audio-toggle {
  display: flex; align-items: center; gap: 5px; cursor: pointer;
  font-size: 11px; color: var(--gray); padding: 6px 9px;
  background: var(--bg2); border: 1px solid var(--border); border-radius: 6px;
  user-select: none; transition: all .2s;
}
.ph-audio-toggle:hover { border-color: #3a3a3a; color: var(--light); }
.ph-audio-toggle input { accent-color: var(--yellow); cursor: pointer; }
.ph-audio-toggle:has(input:checked) { color: var(--yellow); border-color: var(--yellow); }
.ph-out-wrap { position: relative; margin-top: 12px; display: none; }
#ph-out {
  width: 100%; height: 220px; background: #0a0a0a; color: #aaa;
  border: 1px solid var(--border); border-radius: 6px; padding: 12px;
  font-family: monospace; font-size: 11px; resize: vertical; line-height: 1.6;
}
.ph-copy-btn {
  position: absolute; top: 8px; right: 8px;
  background: var(--bg3); border: 1px solid var(--border); color: var(--yellow);
  border-radius: 4px; padding: 4px 12px; font-size: 11px; cursor: pointer;
  font-family: monospace; transition: all .2s;
}
.ph-copy-btn:hover { background: var(--yellow); color: #000; }
.ph-save-row { display: flex; gap: 8px; margin-top: 8px; }
.ph-save-row input { flex: 1; font-size: 12px; padding: 5px 9px; }
.ph-saved-list { margin-top: 12px; }
.ph-saved-item {
  display: flex; align-items: center; gap: 8px;
  background: var(--bg2); border: 1px solid var(--border);
  border-radius: 5px; padding: 7px 10px; margin-bottom: 5px; transition: all .2s;
}
.ph-saved-item:hover { border-color: #3a3a3a; }
.ph-saved-name { flex: 1; color: var(--yellow); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ph-saved-topic { color: #555; font-size: 11px; flex: 2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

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
.clip-row.unsel  { opacity: .5; }
.clip-row.unsel .clip-scene { color: var(--gray); }
.clip-pick { width: 14px; height: 14px; flex-shrink: 0; cursor: pointer; accent-color: var(--yellow); }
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
    <p><b style="color:var(--light)">Prompt Helper:</b> Describe what you want to explain in plain English. Choose a visual theme, pacing, detail level, and optionally toggle <b>🔊 Audio</b> for subtle SFX (write tick on text, gentle whoosh on arrows, soft sine pad on waveforms — capped at ~6-8 cues per scene). Toggle <b>⬜ Transparent</b> to tell Claude not to set a background color, so the scene renders cleanly on a transparent canvas. Hit Build Prompt, copy, paste into Claude.ai. Save favourite prompts to reload them later.</p>
    <p><b style="color:var(--light)">Slate code:</b> Paste a Manim Python scene. Classes auto-detect — pick one from the dropdown. Add a section label, choose quality, hit Render.</p>
    <p><b style="color:var(--light)">Storyboard:</b> Each rendered clip appears below. Click any row to load its code back into the editor. Hover to reveal Play, Download, Delete.</p>
    <p><b style="color:var(--light)">Slates:</b> A Slate saves the entire session including all code. Load a Slate to restore storyboard and auto-load the first clip's code.</p>
    <p><b style="color:var(--light)">Quality:</b> Low (15 fps), Medium (30 fps), High (60 fps). Match your timeline fps when possible.</p>

    <h3 style="margin-top:24px;font-size:16px">📽 DaVinci Resolve Import</h3>
    <p>Use the <b>checkbox</b> on each clip to choose what goes into the EDL. Pick the fps to match your project and hit <b>Export Selected as EDL</b>.</p>
    <p style="margin-left:12px">1. Download each MP4 you want using the ⬇ button on its clip row, or copy the files from <code>~/chalkbot/media/</code> into your usual media folder.</p>
    <p style="margin-left:12px">2. In Resolve, open or create a project. Set <b>Project Settings → Master Settings → Timeline frame rate</b> to match the EDL fps you exported.</p>
    <p style="margin-left:12px">3. Switch to the <b>Edit</b> page. Drag your MP4s into the <b>Media Pool</b> first — Resolve matches them by filename to the EDL.</p>
    <p style="margin-left:12px">4. Right-click in the Media Pool → <b>Timelines → Import → Pre-Conformed EDL</b>… (or <kbd>File → Import → Timeline → Pre-Conformed EDL</kbd>)</p>
    <p style="margin-left:12px">5. Select <code>chalkbot_session.edl</code> from your Downloads folder.</p>
    <p style="margin-left:12px">6. In the dialog set <b>Standard FPS</b> to the same value, click <b>OK</b>. Resolve builds a V1 timeline with your clips in order and your section labels as event comments.</p>
    <p style="color:#888;font-size:12px;margin-top:8px">⚠ The EDL references each clip by basename only (e.g. <code>4f7bae2c_MyScene.mp4</code>) — wherever you put the MP4s, just make sure they're in the Media Pool before importing the EDL.</p>

    <h3 style="margin-top:24px;font-size:16px">⬜ Transparent Overlay (.mov)</h3>
    <p>Check <b>⬜ Transparent</b> in the Prompt Helper to tell Claude not to set a background color, then check <b>⬜ Alpha</b> in the render row before hitting Render. The output will be a <code>.mov</code> with a full alpha channel — only your drawn elements are opaque.</p>
    <p style="margin-left:12px">1. Download the <code>.mov</code> using the ⬇ button on its clip row.</p>
    <p style="margin-left:12px">2. In Resolve's Media Pool, import your background footage and the <code>.mov</code>.</p>
    <p style="margin-left:12px">3. Place the background on V1 and the <code>.mov</code> on V2 in the timeline. Resolve reads the embedded alpha automatically — no key needed.</p>
    <p style="margin-left:12px">4. If the overlay looks wrong, check <b>Inspector → Composite → Composite Mode: Normal</b> and confirm <b>Alpha Mode: Premultiplied</b> or <b>Straight</b> depending on what Manim wrote (try both).</p>
    <p style="color:#888;font-size:12px;margin-top:8px">⚠ Browser preview of <code>.mov</code> files may not play in Chrome/Firefox — download and open locally to verify. Safari plays them natively.</p>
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

    <div class="ph-panel">
      <div class="ph-header">
        <h2>Prompt Helper</h2>
      </div>
      <textarea id="ph-topic" class="ph-topic"
        placeholder="What do you want to explain? e.g. PAM4 eye diagram showing how noise closes the eye"></textarea>
      <div class="ph-controls">
        <select id="ph-theme" data-tip="Visual style">
          <option value="chalk">Chalk</option>
          <option value="blueprint">Blueprint</option>
          <option value="oscilloscope">Oscilloscope</option>
        </select>
        <select id="ph-pace" data-tip="Animation pacing">
          <option value="deliberate">Deliberate</option>
          <option value="snappy">Snappy</option>
        </select>
        <select id="ph-detail" data-tip="Level of detail">
          <option value="overview">Overview</option>
          <option value="detailed">Detailed</option>
        </select>
        <label class="ph-audio-toggle" data-tip="Add subtle SFX: write tick, arrow whoosh, waveform pad">
          <input type="checkbox" id="ph-audio">
          <span>🔊 Audio</span>
        </label>
        <label class="ph-audio-toggle" data-tip="Generate scene for transparent .mov overlay — no background color set">
          <input type="checkbox" id="ph-transparent">
          <span>⬜ Transparent</span>
        </label>
        <button class="btn btn-primary btn-sm" onclick="buildPrompt()" data-tip="Build prompt to copy into Claude">Build Prompt</button>
      </div>

      <div class="ph-out-wrap" id="ph-out-wrap">
        <textarea id="ph-out" readonly></textarea>
        <button class="ph-copy-btn" onclick="copyPrompt()" id="ph-copy-btn">Copy</button>
        <div class="ph-save-row">
          <input type="text" id="ph-save-name" placeholder="Save as… (optional name)">
          <button class="btn btn-sec btn-sm" onclick="savePrompt()">Save</button>
        </div>
      </div>

      <div class="ph-saved-list" id="ph-saved-list"></div>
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
      <label class="ph-audio-toggle" style="margin-bottom:0;align-self:flex-end"
             data-tip="Render with alpha channel (.mov) — transparent background for overlay in DaVinci Resolve">
        <input type="checkbox" id="transparent">
        <span>⬜ Alpha</span>
      </label>
      <button id="render-btn" class="btn btn-primary" onclick="doRender()" data-tip="Render and add to storyboard">▶ Render</button>
    </div>

    <div id="status"></div>
    <div id="preview"></div>

    <hr>
    <h2>Storyboard</h2>
    <div id="storyboard"></div>

    <div class="row" style="margin-top:16px">
      <select id="edl-fps" data-tip="Timeline framerate — match this to your DaVinci project setting" style="width:auto;min-width:90px">
        <option value="24">24 fps</option>
        <option value="25">25 fps</option>
        <option value="30" selected>30 fps</option>
        <option value="50">50 fps</option>
        <option value="60">60 fps</option>
      </select>
      <button class="btn btn-sec"    onclick="exportEDL()"    data-tip="Export checked clips as EDL for DaVinci Resolve">⬇ Export Selected as EDL</button>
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
    const transparent = document.getElementById('transparent').checked;
    const res = await fetch('/render', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code, scene, quality, label, transparent })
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
  const previewSrc = data.preview_filename || data.filename;
  const dlLabel    = data.preview_filename ? '⬇ Download .mov' : '⬇ Download';
  preview.innerHTML = `
    <div class="video-wrap">
      <video controls autoplay src="/video/${escHtml(previewSrc)}"></video>
      <a class="dl-btn" href="/video/${escHtml(data.filename)}" download="${escHtml(data.filename)}" data-tip="${dlLabel}">${dlLabel}</a>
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

  sb.innerHTML = sessionClips.map((clip, i) => {
    const isMov = clip.filename && clip.filename.endsWith('.mov');
    const alphaTag = isMov
      ? `<span style="font-size:10px;color:#888;border:1px solid #333;border-radius:3px;padding:1px 5px;flex-shrink:0">.mov⬜</span>`
      : '';
    return `
    <div class="clip-row${i === activeClipIdx ? ' active' : ''}" id="clip-row-${i}"
         onclick="loadClipCode(${i})">
      <input type="checkbox" class="clip-pick" data-idx="${i}" checked
             onclick="event.stopPropagation()"
             onchange="toggleClipPick(${i}, this.checked)"
             data-tip="Include in EDL export">
      <span class="clip-actions" onclick="event.stopPropagation()">
        <button class="ic-btn" onclick="playClip(${i})" data-tip="Preview">▶</button>
        <a class="ic-btn" href="/video/${escHtml(clip.filename)}" download="${escHtml(clip.filename)}" data-tip="${isMov ? 'Download .mov' : 'Download'}">⬇</a>
        <button class="ic-btn del" onclick="deleteClip(${i})" data-tip="Remove">✕</button>
      </span>
      <span class="clip-num">${i+1}</span>
      ${alphaTag}
      <span class="clip-scene">${escHtml(clip.scene)}</span>
      <span class="clip-dur">${escHtml(clip.duration)}s</span>
      <span class="clip-label">
        <input type="text" value="${escHtml(clip.label)}" placeholder="Section label"
          onclick="event.stopPropagation()"
          onchange="updateLabel(${i}, this.value)">
      </span>
    </div>`;
  }).join('');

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
  const clip      = sessionClips[idx];
  if (!clip) return;
  const previewFn = escHtml(clip.preview_filename || clip.filename);
  const dlFn      = escHtml(clip.filename);
  const dlLabel   = clip.preview_filename ? '⬇ Download .mov' : '⬇ Download';
  const preview   = document.getElementById('preview');
  preview.innerHTML = `
    <div class="video-wrap">
      <video controls autoplay src="/video/${previewFn}"></video>
      <a class="dl-btn" href="/video/${dlFn}" download="${dlFn}" data-tip="${dlLabel}">${dlLabel}</a>
    </div>`;
  preview.scrollIntoView({ behavior: 'smooth' });
}

// ── EDL Export ───────────────────────────────────────────────────────────────
function toggleClipPick(idx, checked) {
  const row = document.getElementById('clip-row-' + idx);
  if (row) row.classList.toggle('unsel', !checked);
}

async function exportEDL() {
  const fps     = document.getElementById('edl-fps').value;
  const checked = [...document.querySelectorAll('.clip-pick:checked')]
                    .map(cb => cb.dataset.idx);
  if (!checked.length) {
    alert('Select at least one clip to export.');
    return;
  }
  const url  = '/export/edl?fps=' + encodeURIComponent(fps)
             + '&clips=' + encodeURIComponent(checked.join(','));
  const res  = await fetch(url);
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

// ── Prompt Helper ────────────────────────────────────────────────────────────
async function buildPrompt() {
  const topic  = document.getElementById('ph-topic').value.trim();
  if (!topic) { alert('Enter a topic first.'); return; }

  const res  = await fetch('/prompt/build', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      topic,
      theme:       document.getElementById('ph-theme').value,
      pace:        document.getElementById('ph-pace').value,
      detail:      document.getElementById('ph-detail').value,
      audio:       document.getElementById('ph-audio').checked,
      transparent: document.getElementById('ph-transparent').checked,
    })
  });
  const data = await res.json();
  if (data.error) { alert(data.error); return; }

  document.getElementById('ph-out').value = data.prompt;
  document.getElementById('ph-out-wrap').style.display = 'block';
  document.getElementById('ph-copy-btn').textContent = 'Copy';
}

function copyPrompt() {
  const ta  = document.getElementById('ph-out');
  const btn = document.getElementById('ph-copy-btn');
  navigator.clipboard.writeText(ta.value).then(() => {
    btn.textContent = 'Copied!';
    setTimeout(() => btn.textContent = 'Copy', 2000);
  });
}

async function savePrompt() {
  const topic = document.getElementById('ph-topic').value.trim();
  const name  = document.getElementById('ph-save-name').value.trim() || topic.slice(0, 40);
  if (!topic) { alert('Build a prompt first.'); return; }
  await fetch('/prompts/save', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      name, topic,
      theme:       document.getElementById('ph-theme').value,
      pace:        document.getElementById('ph-pace').value,
      detail:      document.getElementById('ph-detail').value,
      audio:       document.getElementById('ph-audio').checked,
      transparent: document.getElementById('ph-transparent').checked,
    })
  });
  document.getElementById('ph-save-name').value = '';
  await loadSavedPrompts();
}

async function loadSavedPrompts() {
  const res  = await fetch('/prompts');
  const list = await res.json();
  const el   = document.getElementById('ph-saved-list');
  if (!list.length) { el.innerHTML = ''; return; }
  el.innerHTML = [...list].reverse().map(p => `
    <div class="ph-saved-item">
      <span class="ph-saved-name">${escHtml(p.name)}</span>
      <span class="ph-saved-topic">${escHtml(p.topic)}</span>
      <button class="ic-btn" onclick="loadSavedPrompt(${JSON.stringify(escHtml(p.filename))})" data-tip="Load this prompt">Load</button>
      <button class="ic-btn del" onclick="deleteSavedPrompt(${JSON.stringify(escHtml(p.filename))})" data-tip="Delete">✕</button>
    </div>`).join('');
}

async function loadSavedPrompt(filename) {
  const res  = await fetch('/prompts');
  const list = await res.json();
  const p    = list.find(x => x.filename === filename);
  if (!p) return;
  document.getElementById('ph-topic').value         = p.topic  || '';
  document.getElementById('ph-theme').value         = p.theme  || 'chalk';
  document.getElementById('ph-pace').value          = p.pace   || 'deliberate';
  document.getElementById('ph-detail').value        = p.detail || 'overview';
  document.getElementById('ph-audio').checked       = !!p.audio;
  document.getElementById('ph-transparent').checked = !!p.transparent;
  await buildPrompt();
}

async function deleteSavedPrompt(filename) {
  await fetch('/prompts/delete', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({filename})
  });
  await loadSavedPrompts();
}

// ── Help ─────────────────────────────────────────────────────────────────────
function openHelp()  { document.getElementById('help-modal').classList.add('open'); }
function closeHelp() { document.getElementById('help-modal').classList.remove('open'); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeHelp(); });

// ── Init ─────────────────────────────────────────────────────────────────────
loadStoryboard();
loadSlates();
loadSavedPrompts();
</script>
</body>
</html>
"""

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template_string(HTML)

def clean_pasted_code(code: str) -> str:
    """Strip markdown fences and any prose accidentally pasted from chat UIs."""
    import re
    s = code.strip()
    # If a fenced block exists anywhere, extract the first one
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", s, re.DOTALL)
    if m:
        s = m.group(1)
    else:
        # Strip leading ``` even without a closing fence
        s = re.sub(r"^```(?:python|py)?\s*\n?", "", s)
        s = re.sub(r"\n?```\s*$", "", s)
    return s.strip()


@app.route('/render', methods=['POST'])
def render():
    data        = request.json
    code        = clean_pasted_code(data.get('code', ''))
    scene       = data.get('scene', 'MyScene')
    quality     = data.get('quality', 'l')
    label       = data.get('label', scene)
    transparent = bool(data.get('transparent', False))

    if not code.strip():
        return jsonify(error="No code provided")

    # Catch obviously broken pastes BEFORE shelling out to manim
    try:
        import ast as _ast
        _ast.parse(code)
    except SyntaxError as e:
        return jsonify(error=(
            f"Python syntax error on line {e.lineno}: {e.msg}\n\n"
            "If you copied from a chat UI, the paste may have lost newlines or "
            "truncated line starts. Try copying directly from inside the chat's "
            "code block (use its copy button), and verify the code looks like "
            "normal Python in the editor before rendering."
        ))

    job_id  = uuid.uuid4().hex[:8]
    py_file = os.path.join(SCENES_DIR, f"{job_id}.py")
    with open(py_file, 'w') as f:
        f.write(code)

    cmd = [MANIM, f'-q{quality}', '--media_dir', MEDIA_DIR, py_file, scene]
    if transparent:
        cmd.append('--transparent')

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            return jsonify(error=result.stderr[-1500:])
    except subprocess.TimeoutExpired:
        return jsonify(error="Render timed out (300s)")

    ext     = 'mov' if transparent else 'mp4'
    pattern = os.path.join(MEDIA_DIR, 'videos', job_id, '**', f'{scene}.{ext}')
    matches = glob.glob(pattern, recursive=True)
    if not matches:
        return jsonify(error=f"Output {ext.upper()} not found")

    out_name = f"{job_id}_{scene}.{ext}"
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

    # For transparent .mov, generate a flattened MP4 for browser preview
    preview_name = None
    if transparent:
        preview_name = f"{job_id}_{scene}_preview.mp4"
        preview_path = os.path.join(MEDIA_DIR, preview_name)
        try:
            subprocess.run(
                ['ffmpeg', '-y', '-i', out_path,
                 '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                 '-pix_fmt', 'yuv420p', preview_path],
                capture_output=True, timeout=60
            )
            if not os.path.exists(preview_path):
                preview_name = None
        except Exception:
            preview_name = None

    session = load_session()
    session.append({
        'scene':           scene,
        'label':           label,
        'filename':        out_name,
        'preview_filename': preview_name,
        'duration':        duration,
        'job_id':          job_id,
        'code':            code,
        'transparent':     transparent,
    })
    save_session(session)
    return jsonify(filename=out_name, preview_filename=preview_name, duration=duration)

@app.route('/video/<filename>')
def video(filename):
    path = os.path.join(MEDIA_DIR, filename)
    if not os.path.exists(path):
        return "Not found", 404
    mime = 'video/quicktime' if filename.endswith('.mov') else 'video/mp4'
    return send_file(path, mimetype=mime)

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
    session = load_session()

    # Timeline framerate
    try:
        fps = int(request.args.get('fps', 30))
    except (TypeError, ValueError):
        fps = 30
    if fps not in (24, 25, 30, 50, 60):
        fps = 30

    # Optional clip-selection: ?clips=0,2,3  (omit to export all)
    sel_param = request.args.get('clips', '').strip()
    if sel_param:
        try:
            selected = {int(x) for x in sel_param.split(',') if x.strip() != ''}
        except ValueError:
            selected = None
    else:
        selected = None  # None = include everything

    def tc(frames: int) -> str:
        h = (frames // (fps * 3600)) % 24
        m = (frames // (fps * 60))   % 60
        s = (frames // fps)          % 60
        f =  frames % fps
        return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"

    lines = ["TITLE: Chalkbot Session", "FCM: NON-DROP FRAME", ""]
    rec_pos   = fps * 3600   # 01:00:00:00 record-start convention
    event_num = 0

    for idx, clip in enumerate(session):
        if selected is not None and idx not in selected:
            continue
        # Skip orphans
        if not os.path.exists(os.path.join(MEDIA_DIR, clip['filename'])):
            continue

        event_num += 1
        dur_frames = max(1, round(clip.get('duration', 0) * fps))
        rec_end    = rec_pos + dur_frames

        lines.append(
            f"{event_num:03d}  "
            f"{'AX':<8} "
            f"{'V':<5} "
            f"{'C        '}"
            f"{tc(0)} {tc(dur_frames)} {tc(rec_pos)} {tc(rec_end)}"
        )
        lines.append(f"* FROM CLIP NAME: {clip['filename']}")
        # Basename only — Resolve will look for the file in its media pool / project search paths
        lines.append(f"* SOURCE FILE: {clip['filename']}")
        if clip.get('label'):
            lines.append(f"* COMMENT: {clip['label']}")
        lines.append("")
        rec_pos = rec_end

    body = "\n".join(lines) + "\n"
    return Response(body, mimetype='text/plain',
                    headers={"Content-Disposition":
                             "attachment; filename=chalkbot_session.edl"})

# ── Prompt Helper ─────────────────────────────────────────────────────────────

_THEMES = {
    'chalk':        ("Use WHITE, YELLOW (#FFD700), and GREEN_E on the default Manim dark background. "
                     "Clean chalkboard aesthetic — bold strokes, clear labels. Stroke widths 3-5."),
    'blueprint':    ("Use BLUE_B, TEAL_B, and WHITE on dark blue (`config.background_color = '#0a1628'`). "
                     "Technical drafting feel. Add a faint NumberPlane(background_line_style={'stroke_opacity':0.15}) for grid."),
    'oscilloscope': ("Monochrome only — use '#00FF41' (bright green) for all elements on near-black "
                     "(`config.background_color = '#050505'`). CRT trace aesthetic: no fills, strokes only, "
                     "stroke_width=2. Labels in the same green."),
}
_PACES = {
    'deliberate': ("Add self.wait(1) between major animation steps and self.wait(0.5) after labels. "
                   "Use run_time=2 for key Create/Write animations. Let each idea land. "
                   "Total scene runtime around 15-20 seconds."),
    'snappy':     ("Keep waits to self.wait(0.3) max. Use run_time=0.6 for most animations. "
                   "Tight, demo-ready cadence. Total scene runtime around 8-12 seconds."),
}
_DETAILS = {
    'overview':  ("Conceptual only — shapes, arrows, plain Text labels (NOT MathTex). No equations. "
                  "Accessible to a broad audience. Prefer 3-5 clear beats over many micro-steps."),
    'detailed':  ("Include MathTex equations where they aid understanding, numerical values, "
                  "labeled axes with tick marks via Axes(...).add_coordinates(). Engineer-level precision. "
                  "Still keep it visually clean — equations off to the side, not crowding the diagram."),
}

_PROMPT_TEMPLATE = """\
You are an expert Manim Community Edition (manim ~v0.18+) programmer creating Signal Integrity explainer animations for Keysight Technologies engineers.

## Task
Write a complete, immediately-runnable Manim CE scene that explains:
**{topic}**

## Hard requirements
- First line MUST be: `from manim import *` (this also exposes `np` for numpy)
- Define EXACTLY ONE `Scene` subclass with a descriptive PascalCase name that reflects the topic
- No imports other than manim; no external files, fonts, images, or assets
- Code must run with: `manim -ql script.py SceneName` and produce an MP4 with no errors
- End the `construct` method with `self.wait(2)` so the final frame holds before the clip ends

## Output formatting (CRITICAL — copy-paste robustness)
- Wrap the ENTIRE response in a single fenced code block: open with ```python on its own line and close with ``` on its own line
- Output NOTHING outside the fences — no prose before, no explanation after
- Use STANDARD Python formatting:
  - One statement per line — NEVER collapse multiple statements onto a single line
  - 4-space indentation, never tabs
  - One blank line between method definitions
  - Line breaks after `:` for class/def/if/for/while bodies
- Do NOT minify, do NOT one-line, do NOT strip whitespace. The user will copy this directly into a code editor.

## CRITICAL — coordinate rules (these mistakes crash at render time)
- ALL points are 3-element arrays: `np.array([x, y, 0])` — NEVER `np.array([x, y])`
- VMobject point arrays must have shape `(N, 3)`. Shape `(N, 2)` raises
  `ValueError: could not broadcast input array from shape (1,2) into shape (1,3)`
- Do NOT call `VMobject().set_points(...)` or `set_anchors_and_handles(...)` directly — use built-in mobjects instead
- Use `axes.c2p(x, y)` (NOT `np.array([x, y])`) to get a screen point from an Axes — it returns a proper 3D point
- Use direction constants `UP, DOWN, LEFT, RIGHT, ORIGIN, UL, UR, DL, DR, IN, OUT` instead of raw arrays
- For custom curves use `axes.plot(lambda x: f(x), x_range=[a, b])` or
  `ParametricFunction(lambda t: np.array([x(t), y(t), 0]), t_range=[a, b])` — never assemble point arrays by hand
- `CubicBezier(p0, p1, p2, p3)` requires 4 explicit 3D anchor points

## CRITICAL — Manim CE API rules (NOT 3b1b's manimgl)
- Animations: `Create`, `Write`, `FadeIn`, `FadeOut`, `Transform`, `ReplacementTransform`,
  `TransformMatchingShapes`, `Indicate`, `GrowArrow`, `GrowFromCenter`, `Uncreate`, `DrawBorderThenFill`
- DO NOT use `ShowCreation` (renamed to `Create`), `TexMobject` (renamed to `MathTex`), `TextMobject` (renamed to `Tex`)
- Mobjects: `Text` for plain text, `MathTex` for equations, `Tex` for full LaTeX paragraphs
- DEFAULT to `Text` over `MathTex`/`Tex` unless an equation is essential — `Text` doesn't need a LaTeX install
- Animating method calls: `self.play(mob.animate.shift(UP))` — NOT `self.play(mob.shift(UP))`
- Color constants: `RED, GREEN, BLUE, YELLOW, WHITE, BLACK, GRAY, TEAL, MAROON, GOLD, PURPLE, ORANGE, PINK`
  plus shades `BLUE_A`-`BLUE_E`, `RED_A`-`RED_E`, etc. Hex strings like `'#00FF41'` are also fine.
- Use `VGroup(...).arrange(direction, buff=0.4)` for multi-element layouts — never hard-code positions for groups
- Position with `.next_to(other, DIRECTION, buff=0.3)`, `.move_to(...)`, `.shift(...)`, `.to_edge(UP)`, `.to_corner(UL)`
- Set background via `config.background_color = '#xxxxxx'` at the top of `construct` (before adding mobjects)

## CRITICAL — Do NOT invent methods. Calling a nonexistent method on an Axes/Mobject raises
`TypeError: getter() got an unexpected keyword argument 'color'` because Manim falls through to
a property getter. ONLY use these documented patterns:

- **Gridlines on axes** → use `NumberPlane(x_range=..., y_range=..., background_line_style={{"stroke_opacity": 0.3, "stroke_color": GRAY}})` instead of `Axes`. There is NO `axes.get_grid_lines()`, NO `axes.add_grid()`, NO `axes.show_grid()`.
- **Axis labels** → `axes.get_axis_labels(Text("t"), Text("V"))` returns a VGroup. Add it with `self.play(Write(labels))`.
- **Tick numbers on axes** → pass `axis_config={{"include_numbers": True}}` to `Axes(...)`, OR call `axes.add_coordinates()` after creation.
- **Plot a function on axes** → `axes.plot(lambda x: f(x), x_range=[a, b], color=BLUE)`. Returns a `ParametricFunction`.
- **Plot a horizontal line at y=k** → `axes.plot(lambda x: k, x_range=[a, b])`, NOT `axes.get_horizontal_line()`.
- **Color a mobject after creation** → `mob.set_color(RED)` or `mob.set_fill(RED, opacity=0.5)` or `mob.set_stroke(RED, width=3)`.
- **Opacity** → `mob.set_opacity(0.5)` (whole mobject) or per-component `set_fill(opacity=...)`/`set_stroke(opacity=...)`.
- **Make a dashed line** → `DashedLine(start, end, dash_length=0.1)` — there is NO `Line(...).make_dashed()`.
- **Brace a region** → `Brace(mobject, direction=DOWN)` then `brace.get_text("label")` or `brace.get_tex("k")`.
- **Highlight / box a region** → `SurroundingRectangle(mobject, color=YELLOW, buff=0.1)`.

If a method or kwarg is not on this list and you're not 100% certain it exists in current Manim CE, find a different way to express it using only the patterns above.

## Layout & composition rules
- Manim frame is ~14.2 wide × 8 tall. Keep elements within roughly x ∈ [-6.5, 6.5], y ∈ [-3.5, 3.5]
- Title at top via `.to_edge(UP)`; main content centered or below; never let elements overlap unintentionally
- Before introducing a new beat, `FadeOut` or `Transform` previous content — don't pile up clutter
- For axes, use `Axes(x_range=[xmin, xmax, xstep], y_range=[ymin, ymax, ystep], x_length=8, y_length=4)` and shift if needed
- Always pair an Axes object with axis labels using `axes.get_axis_labels(Text("t"), Text("V"))`

## Robustness rules
- Guard `lambda` functions passed to `axes.plot` against domain errors: avoid `1/x`, `log(x)`, `sqrt(x)` on x-ranges that include 0 or negatives
- For oscillating / decaying waveforms use `np.sin`, `np.cos`, `np.exp` (numpy is `np` after `from manim import *`)
- Prefer 3-5 clear animation beats over 15 micro-steps
- Do NOT use `add_updater` for time-based animations unless essential — prefer explicit `Transform` between two states
- When drawing many overlapping traces (e.g. eye diagrams), use a `VGroup` of `axes.plot(...)` calls in a loop — typically 20-40 traces is enough

## Visual style
{theme_desc}

## Pacing
{pace_desc}

## Level of detail
{detail_desc}

## Signal integrity context — use accurate engineering representations
- **PAM4**: 4 voltage levels (e.g. -3, -1, +1, +3) and 3 distinct eye openings — NOT a binary signal
- **NRZ / PAM2 eye diagram**: overlay 25-40 short bit-period traces with small voltage/timing jitter; the eye is the open region in the center
- **S-parameters (S11/S21)**: log-frequency x-axis (use `LogBase` axis or label ticks 1MHz, 10MHz, 100MHz, 1GHz, 10GHz); dB y-axis with NEGATIVE values for loss
- **TDR**: x-axis = time or distance; y-axis = impedance (Ω); show step-response with reflections at impedance discontinuities
- **Jitter**: RJ is Gaussian (bell curve), DJ is bounded/deterministic (often two delta peaks), TJ = convolution
- **BER curves**: log Y axis from ~1e-12 to 1e-3, linear X axis (SNR or eye amplitude)
- **Insertion loss / return loss**: dB units, negative numbers (loss is negative dB by convention)
- **ISI**: bandwidth-limited channel smears bit transitions, closing the eye horizontally
- **CTLE**: high-frequency boost shown as a peaking transfer function in dB vs log frequency
- **Mask testing**: hexagonal mask polygon overlaid on the eye opening; violations = traces crossing the mask

## Self-check before finalizing
Mentally trace through the code and verify:
1. Every coordinate is `np.array([x, y, 0])` or a direction constant — no bare `[x, y]`
2. Every method-call animation uses `.animate` (e.g. `mob.animate.shift(UP)`)
3. Every animation name exists in current Manim CE (no `ShowCreation`, no `TexMobject`)
4. Every method called on an Axes/Mobject is in the allowed list above (NO `get_grid_lines`, NO `add_grid`, NO `show_grid`, NO `make_dashed`)
5. Every `axes.plot` lambda is safe across its `x_range` (no division by zero, no log of negatives)
6. No mobject is positioned off-frame
7. The scene ends with `self.wait(2)`
8. The code is properly formatted with one statement per line and 4-space indentation
9. The output is wrapped in a single ```python ... ``` fenced block with nothing outside it\
"""


_TRANSPARENT_SECTION = """\

## Transparent background (overlay mode)
This scene will be rendered with a transparent background using Manim's `--transparent` flag.
Key rules for overlay-ready code:
- Do NOT set `config.background_color` anywhere in `construct` — the background must stay transparent
- Avoid `BackgroundRectangle` or any full-frame filled rectangle behind content
- Filled shapes (circles, rectangles, arrows with fill) are fine — only the areas covered by mobjects will be opaque in the final alpha-channel video
- The scene is designed to be composited on top of other footage or images in DaVinci Resolve
- Annotations, callout arrows, and labels on a transparent canvas work especially well in this mode\
"""

_AUDIO_SECTION = """\

## Audio effects (subtle — restraint is the goal)
Add brief sound effects via `self.add_sound(path, gain=-15)` IMMEDIATELY before the
matching `self.play(...)` call. Use these absolute paths only — do NOT invent others:

- Before `self.play(Write(text))` (any Text or MathTex):
  `self.add_sound("/home/tim/chalkbot/sounds/write.mp3", gain=-15)`
- Before `self.play(Create(arrow))` or `self.play(GrowArrow(...))`:
  `self.add_sound("/home/tim/chalkbot/sounds/whoosh.mp3", gain=-12)`
- Before `self.play(Create(plot))` where `plot = axes.plot(...)` or similar waveform:
  `self.add_sound("/home/tim/chalkbot/sounds/wave.mp3", gain=-15)`

Rules:
- ONE sound per `self.play(...)` call. Never stack.
- NO sounds for `FadeIn`, `FadeOut`, `Transform`, `ReplacementTransform`, `Indicate`, or `self.wait(...)`. Those are silent.
- 6-8 sound calls TOTAL is the upper bound for a scene. Less is better.
- ONLY the three paths above are valid. Do not add other sounds.\
"""


def build_prompt_text(topic, theme, pace, detail, audio=False, transparent=False):
    body = _PROMPT_TEMPLATE.format(
        topic=topic,
        theme_desc=_THEMES.get(theme, _THEMES['chalk']),
        pace_desc=_PACES.get(pace, _PACES['deliberate']),
        detail_desc=_DETAILS.get(detail, _DETAILS['overview']),
    )
    if transparent:
        body += _TRANSPARENT_SECTION
    if audio:
        ensure_sounds()
        body += _AUDIO_SECTION
    return body


def list_saved_prompts():
    out = []
    for fn in sorted(glob.glob(os.path.join(PROMPTS_DIR, '*.json'))):
        with open(fn) as f:
            d = json.load(f)
        out.append({
            'filename':    os.path.basename(fn),
            'name':        d.get('name', 'Untitled'),
            'topic':       d.get('topic', ''),
            'theme':       d.get('theme', 'chalk'),
            'pace':        d.get('pace', 'deliberate'),
            'detail':      d.get('detail', 'overview'),
            'audio':       d.get('audio', False),
            'transparent': d.get('transparent', False),
            'created':     d.get('created', ''),
        })
    return out


@app.route('/prompt/build', methods=['POST'])
def prompt_build():
    data        = request.json or {}
    topic       = data.get('topic', '').strip()
    theme       = data.get('theme',  'chalk')
    pace        = data.get('pace',   'deliberate')
    detail      = data.get('detail', 'overview')
    audio       = bool(data.get('audio', False))
    transparent = bool(data.get('transparent', False))
    if not topic:
        return jsonify(error="No topic provided"), 400
    return jsonify(prompt=build_prompt_text(topic, theme, pace, detail, audio, transparent))


@app.route('/prompts')
def prompts_list():
    return jsonify(list_saved_prompts())


@app.route('/prompts/save', methods=['POST'])
def prompts_save():
    data        = request.json or {}
    name        = data.get('name', 'Untitled').strip()
    topic       = data.get('topic', '').strip()
    theme       = data.get('theme',  'chalk')
    pace        = data.get('pace',   'deliberate')
    detail      = data.get('detail', 'overview')
    audio       = bool(data.get('audio', False))
    transparent = bool(data.get('transparent', False))
    slug   = name.lower().replace(' ', '_')[:32]
    ts     = datetime.now().strftime('%Y%m%d_%H%M%S')
    fn     = f"{slug}_{ts}.json"
    with open(os.path.join(PROMPTS_DIR, fn), 'w') as f:
        json.dump({'name': name, 'topic': topic, 'theme': theme,
                   'pace': pace, 'detail': detail, 'audio': audio,
                   'transparent': transparent,
                   'created': datetime.now().strftime('%Y-%m-%d %H:%M')}, f, indent=2)
    return jsonify(ok=True, filename=fn)


@app.route('/prompts/delete', methods=['POST'])
def prompts_delete():
    fn   = (request.json or {}).get('filename', '')
    path = os.path.join(PROMPTS_DIR, fn)
    if os.path.exists(path):
        os.remove(path)
    return jsonify(ok=True)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=7800, debug=False)
