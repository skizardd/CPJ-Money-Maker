# ☕🍕 CPJ Money Maker

A Windows desktop automation bot for Club Penguin Journey ordering workflows.

Press two key sequences on a configurable interval to serve coffee or pizza — with a clean dark UI, tray icon support, and humanized variable timing.

---

## Features

- **Coffee mode** — presses `E` then `C`
- **Pizza mode** — presses `E` then `Z`
- **Static interval** — fixed cadence (default: 2 s)
- **Variable interval** — randomized between min/max (default: 1–5 s) for humanized timing
- **Stop / Pause / Resume** controls
- **Live counters** with reset
- **Minimize to system tray** — stays out of your way while running
- **Target-window protection** — only sends keys when the saved window is active
- **Global hotkeys** — control the bot without clicking
- **Theme preset** — save/load/reset colors via Settings

---

## Requirements

- Windows 10 or 11
- Python 3.10+

---

## Installation

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

---

## Running

```powershell
python main.py
```

---

## Usage

1. Open and focus the target game window.
2. Press **F9** or click **Set Window**.
3. Click **☕ Coffee** or **🍕 Pizza** (or use Page Up / Page Down).
4. Click **▶ Start** or press **Delete**.
5. Press **Esc** to pause, **End** to stop, **Ctrl+Q** to quit.
6. Close the window to minimize to tray — right-click the tray icon to restore or quit.

---

## Hotkeys

| Hotkey | Action |
|---|---|
| `F9` | Set active window |
| `Delete` | Start / Resume |
| `Esc` | Pause |
| `End` | Stop |
| `Page Up` | Coffee mode |
| `Page Down` | Pizza mode |
| `Ctrl+Q` | Quit |

---

## Interval Modes

**Static** — fires every N seconds (configurable in the interval panel).

**Variable** — fires at a random delay between Min and Max seconds after each press. Useful for avoiding detection or matching natural behavior.

---

## Settings

Click **⚙ Settings** to customize theme colors, and save/load/reset a JSON preset (`auto_order_theme.json`).

---

## Project Layout

```
├── main.py               Entry point
├── requirements.txt
├── assets/
│   └── tray_icon.png
├── src/
│   ├── state.py          Shared BotState dataclass
│   ├── theme.py          Color defaults + CTk appearance
│   ├── window_targeting.py  win32gui helpers
│   ├── settings.py       Preset save/load
│   ├── automation.py     Worker thread
│   ├── hotkeys.py        Global hotkey registration
│   └── app.py            CustomTkinter UI
└── other_bots/           Legacy scripts (dance bots, mini bots, tools)
```

---

## Safety

The bot only sends keypresses when the saved target window is currently in the foreground. Always confirm your target window before starting.
