# CPJ Money Maker

## Project
- Name: CPJ Money Maker
- Purpose: Windows desktop automation bot for Club Penguin Journey ordering (presses E+C for coffee, E+Z for pizza on a timer)
- Repo: https://github.com/skizardd/CPJ-Money-Maker
- Local path: C:\Users\skiz\PycharmProjects\CPJ-Money-Maker
- Run: python main.py (from project root, uses .venv)

## Stack
- UI: CustomTkinter (dark theme, green accent)
- Tray: pystray + Pillow
- Automation: pyautogui, keyboard
- Window targeting: pywin32 (win32gui)
- Python: 3.10+, venv at .venv\

## Key files
- main.py -- entry point (sys.path insert, calls App())
- src/state.py -- BotState dataclass singleton, all shared state, threading.Lock
- src/app.py -- CompactBar class + App class (CustomTkinter UI)
- src/automation.py -- worker() daemon thread, keypress logic
- src/hotkeys.py -- register(app) / unregister()
- src/settings.py -- preset save/load, PRESET_PATH
- src/theme.py -- DEFAULT_COLORS, DEFAULT_INTERVAL, apply_appearance()
- src/window_targeting.py -- get_foreground_window(), get_window_title()
- docs/ARCHITECTURE.md -- full module and design reference
- docs/RUNBOOK.md -- install, usage, troubleshooting
- docs/sessions/LATEST.md -- last session summary (read this when resuming)

## State model
BotState fields: target_window, running, paused, stopped, mode ("coffee"|"pizza"), counts, interval_mode ("static"|"variable"), interval_seconds (default 2.0), interval_min (1.0), interval_max (5.0), worker_thread_started, lock

State transitions:
- Stopped (default): stopped=True, running=False, paused=False
- Running: stopped=False, running=True, paused=False
- Paused: running=True, paused=True
- Hard stop: running=False, paused=False, stopped=True

## Hotkeys
F9=set window, Delete=start, Esc=pause, End=stop, PgUp=coffee, PgDn=pizza, Ctrl+Q=quit

## Conventions
- Always spawn Haiku 4.5 agent teams for parallel/independent tasks to reduce context usage
- No emojis in any output, code, comments, or documentation (existing app UI button emojis are exempt)
- Use /compact after large blocks of work
- Session summaries written to docs/sessions/LATEST.md -- read at session start to restore context
- All shared state accessed under state.lock
- Tkinter/CTk widgets updated only from main thread via root.after()
- Preset file auto_order_theme.json is gitignored, lives at project root

## Other bots (not the main project)
Legacy scripts in other_bots/{dance,ordering,mini_bots,tools,data}/ -- not part of the ordering bot.
