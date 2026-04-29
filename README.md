# Chalkbot

A local Manim render server and storyboard tool for building Signal Integrity explainer videos.

## What it does

- Paste a Manim Python scene into the editor, pick a scene class, and hit **Render**
- Rendered clips accumulate in the **Storyboard** — click any row to reload its code into the editor
- Save the full session (all clips + code) as a named **Slate** for later recall
- Export an **EDL** for import into DaVinci Resolve (`File → Import Timeline → EDL`)

## Setup

```bash
python3 -m venv ~/venvs/chalkbot
source ~/venvs/chalkbot/bin/activate
pip install manim flask
```

## Running

```bash
source ~/venvs/chalkbot/bin/activate
cd ~/chalkbot
python chalkbot.py
```

Open **http://localhost:7800** in your browser.

## Project structure

```
chalkbot.py      # Flask server + single-file UI
test_scene.py    # Sample Manim scene (ScopeIntro)
media/           # Rendered MP4s (runtime, not committed)
scenes/          # Temporary .py files per render job (runtime)
slates/          # Saved session JSON files (runtime)
```

## Quality settings

| Option | Flag | Use for |
|--------|------|---------|
| Low    | `-ql` | Fast iteration |
| Medium | `-qm` | Review |
| High   | `-qh` | Final render |

## Author

Tim Fairfield — Keysight Technologies
