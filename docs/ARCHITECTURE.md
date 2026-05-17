# CPJ Money Maker - Architecture

**Version:** 1.0  
**Last Updated:** 2025-02-17  
**Repository:** https://github.com/skizardd/CPJ-Money-Maker

## Overview

CPJ Money Maker is a Windows desktop automation bot for Club Penguin Journey ordering workflows. It automates repetitive coffee and pizza ordering tasks via keyboard input emulation, with a feature-rich GUI for mode selection, timing control, and real-time monitoring.

The application is built with CustomTkinter for the UI, uses global hotkeys for control, and implements a daemon worker thread for non-blocking automation. All state is centrally managed and thread-safe via locks.

## Repository Layout

```
CPJ-Money-Maker/
├── main.py                      ← Entry point: initializes sys.path, creates App()
├── requirements.txt             ← Pip dependencies
├── .gitignore
├── README.md
│
├── assets/
│   └── tray_icon.png           ← System tray icon (64×64)
│
├── docs/
│   ├── ARCHITECTURE.md          ← This file
│   └── RUNBOOK.md               ← Operational guide
│
├── src/
│   ├── __init__.py
│   ├── state.py                 ← BotState dataclass + singleton
│   ├── theme.py                 ← Colors, defaults, appearance setup
│   ├── window_targeting.py      ← Win32 window management
│   ├── settings.py              ← Preset save/load with validation
│   ├── automation.py            ← Worker daemon thread
│   ├── hotkeys.py               ← Global hotkey registration
│   └── app.py                   ← Main UI: App + CompactBar classes
│
└── other_bots/                  ← Legacy/experimental automation scripts
    ├── dance/                   ← Dance minigame bots
    ├── ordering/                ← Earlier ordering bot versions
    ├── mini_bots/               ← Snowballs, mining, bell-ringing
    ├── tools/                   ← Click recording, keyboard logging
    └── data/
```

## Core Modules

### main.py

Entry point that adjusts the Python path to allow relative imports from `src/` and instantiates the GUI.

```python
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.app import App

if __name__ == "__main__":
    App()
```

**Key responsibility:** Bootstrap the application.

---

### src/state.py

Centralized, thread-safe state management via a singleton dataclass with a threading lock.

**BotState dataclass:**

```python
@dataclass
class BotState:
    target_window: int | None         # Win32 HWND of target automation window
    running: bool = False             # Bot is actively running
    paused: bool = False              # Bot is paused (preserves state)
    stopped: bool = True              # Bot is stopped (default state)
    
    mode: str | None = None           # "coffee" | "pizza" | None
    counts: dict                      # {"coffee": <int>, "pizza": <int>}
    
    interval_mode: str = "static"     # "static" | "variable"
    interval_seconds: float = 2.0     # Fixed delay for static mode
    interval_min: float = 1.0         # Min random delay for variable mode
    interval_max: float = 5.0         # Max random delay for variable mode
    
    worker_thread_started: bool = False  # Flag to prevent duplicate threads
    lock: threading.Lock              # Protects all fields from race conditions
```

**Global singleton:**
```python
state = BotState()
```

**Thread safety:** All state reads/writes must occur within `with state.lock:` blocks.

---

### src/theme.py

Appearance configuration and color constants.

**Color palette (dark theme):**
```python
DEFAULT_COLORS = {
    "window_bg": "#0f172a",           # Navy background
    "text": "#e2e8f0",                # Slate-200 text
    "button_active_bg": "#16a34a",    # Green-600 (active state)
    "button_inactive_bg": "#334155",  # Slate-700 (inactive state)
    "counter_bg": "#1f2937",          # Gray-800 (counter strip)
}
```

**Default intervals:**
```python
DEFAULT_INTERVAL = 2.0              # Static mode default: 2 seconds
DEFAULT_INTERVAL_MIN = 1.0          # Variable mode min: 1 second
DEFAULT_INTERVAL_MAX = 5.0          # Variable mode max: 5 seconds
```

**apply_appearance():** Sets CustomTkinter dark mode with green theme.

---

### src/window_targeting.py

Win32 window management using `pywin32`.

```python
def get_foreground_window() -> int:
    """Returns the HWND of the active foreground window."""
    return win32gui.GetForegroundWindow()

def get_window_title(hwnd: int) -> str:
    """Returns window title or fallback strings."""
    # Returns: title | "(untitled)" | "(unknown)"
```

**Purpose:** Target specific windows for automation and display in the UI.

---

### src/settings.py

Preset persistence and validation. Presets are stored as JSON at the project root.

**Preset file location:**
```
auto_order_theme.json    (gitignored)
```

**Preset schema:**
```json
{
  "colors": {
    "window_bg": "#0f172a",
    "text": "#e2e8f0",
    "button_active_bg": "#16a34a",
    "button_inactive_bg": "#334155",
    "counter_bg": "#1f2937"
  },
  "interval_seconds": 2.0,
  "interval_mode": "static",
  "interval_min": 1.0,
  "interval_max": 5.0
}
```

**Key functions:**

- **save_preset(colors, interval_seconds, interval_mode, interval_min, interval_max)**
  - Validates and persists the current configuration.
  - Fills missing color keys with defaults.

- **load_preset() → dict**
  - Loads and validates preset from disk.
  - Clamps intervals to [0.1, 60.0] seconds.
  - Sanitizes color hex values.
  - Raises `FileNotFoundError` if preset does not exist.
  - Returns dict with "colors", "interval_seconds", "interval_mode", "interval_min", "interval_max" keys.

---

### src/automation.py

Worker daemon thread that executes keypresses on a schedule.

```python
def worker() -> None:
```

**Main loop logic:**

1. Read state atomically (mode, target window, interval config).
2. If stopped/not running/paused, sleep 0.1s and loop.
3. If ready to press (time elapsed, correct mode, target is foreground window):
   - Send E keypress, then C (coffee) or Z (pizza).
   - Increment counter.
   - Log to console.
   - Calculate next press timestamp.
4. Sleep 0.05s to prevent busy-looping.

**Interval calculation:**

- **Static mode:** `next_press_at = time.time() + interval_seconds`
- **Variable mode:** `next_press_at = time.time() + random.uniform(min, max)`

**Window validation:** Keypress only fires if target window matches current foreground window.

---

### src/hotkeys.py

Global hotkey registration via the `keyboard` library.

**register(app) → None**
Binds 7 hotkeys to app methods:
- F9 → set_active_window
- Delete → start_script
- Esc → pause_script
- End → stop_script
- Page Up → set_mode_coffee
- Page Down → set_mode_pizza
- Ctrl+Q → on_quit

**unregister() → None**
Unhooks all registered hotkeys on exit.

---

### src/app.py

Main GUI with two classes: `CompactBar` (floating toolbar) and `App` (main window).

#### CompactBar Class

A small (280×56), always-on-top, drag-able floating toolbar with icon buttons.

**Key features:**
- `overrideredirect=True`: No titlebar/decorations.
- `attributes("-topmost", True)`: Stays above other windows.
- Drag handle (⠿) for repositioning.
- 5 icon buttons: ☕ (coffee), 🍕 (pizza), ▶ (start), ⏸ (pause), ⏹ (stop).
- Expand button (⛶): Restores main window.

**Methods:**
- `refresh()`: Updates button colors based on state (e.g., coffee button green when coffee mode active).
- `destroy()`: Closes the toplevel.

#### App Class

Main CustomTkinter window with controls, settings, and tray support.

**Window structure:**

1. **Header** (row 0): "☕🍕 CPJ Money Maker" title.
2. **Top controls** (row 1): Set Window, Start, Pause, Stop, Settings, Compact (6 buttons).
3. **Mode buttons** (row 2): Coffee (E→C), Pizza (E→Z) (2 buttons, full width).
4. **Counter strip** (row 3): Coffee count, Pizza count, Reset button.
5. **Status bar** (row 4): Current state (● Stopped/Paused/Running), mode, target window title.
6. **Interval panel** (row 5):
   - Segmented button: Static / Variable.
   - Static frame: "Every X seconds" entry.
   - Variable frame: "Min X s Max Y s" entries.
7. **Legend** (row 6): Hotkey reference.
8. **Spacer** (row 7): Empty, weighted row for flexible layout.

**Key methods:**

- **set_active_window()**: Captures foreground window HWND.
- **set_mode_coffee() / set_mode_pizza()**: Sets automation mode.
- **start_script()**: Launches worker daemon if not already started, sets running=True.
- **pause_script()**: Sets paused=True (worker still alive, no keypresses).
- **stop_script()**: Sets running=False, stopped=True.
- **reset_counters()**: Zeros both counts.
- **open_settings()**: Modal settings dialog with color pickers.
- **save_preset() / load_preset() / reset_to_defaults()**: Preset management.
- **toggle_compact()**: Hides main window, shows CompactBar (or restores).
- **_ui_updater()**: 150ms polling loop updates counters, button states, status label.
- **_on_close_button()**: Minimizes to system tray instead of exiting.
- **on_quit()**: Unregisters hotkeys, stops tray, destroys window.

**Settings dialog:**
Modal window with 5 color pickers (window bg, text, active button, inactive button, counter strip) and preset buttons (Save, Load, Reset).

**Tray integration:**
- On close button, window minimizes to tray via pystray.
- Tray menu: "Restore" (brings window back) and "Quit" (exits app).
- Fallback: If pystray unavailable, closes app immediately.

---

## Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Hotkeys (keyboard library)                      │
│  F9 | Delete | Esc | End | PgUp | PgDn | Ctrl+Q                        │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                    ┌────────────▼─────────────┐
                    │    App (main window)     │
                    │  or CompactBar           │
                    │  (callbacks)             │
                    └────────────┬─────────────┘
                                 │ with state.lock:
                    ┌────────────▼─────────────┐
                    │   BotState (singleton)   │
                    │  - mode, running, etc.   │
                    │  - interval config       │
                    │  - target_window         │
                    │  - counts                │
                    └────────────┬─────────────┘
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
        │ (read)                 │ (read)                 │ (read)
        │                        │                        │
   ┌────▼─────────┐      ┌───────▼──────┐        ┌──────▼────────┐
   │ UI Updater   │      │   Worker     │        │ Settings I/O  │
   │ (150ms tick) │      │   (daemon)   │        │ (on demand)   │
   │ - refresh    │      │   - keypress │        │ - save/load   │
   │   UI         │      │   - counters │        │   preset      │
   │ - update     │      │   - interval │        │ - validate    │
   │   counters   │      └──────────────┘        └───────────────┘
   └──────────────┘
```

---

## State Machine

The bot operates in 4 states controlled by `running`, `paused`, and `stopped` flags:

```
                     ┌──────────────────────────────┐
                     │  INITIAL (Stopped)           │
                     │  running=F, paused=F, stoppd=T
                     └──────────────────┬───────────┘
                                        │ start_script()
                                        │ (launch worker, set flags)
                                        ▼
       ┌────────────────────────┐  ┌──────────────────────────┐
       │  RUNNING                │◄─┤  RUNNING                │
       │  running=T, paused=F    │  │  (worker emits keypres) │
       │  stopped=F              │  │  running=T, paused=F    │
       │                         │  │  stopped=F              │
       └────────────┬────────────┘  └────────────┬────────────┘
                    │                            │
                    │ pause_script()             │ pause_script()
                    │ (set paused=T)             │
                    │                            ▼
                    │            ┌──────────────────────────┐
                    │            │  PAUSED                  │
                    │            │  running=T, paused=T     │
                    │            │  stopped=F               │
                    │            │  (worker skips)          │
                    │            └────────────┬─────────────┘
                    │                         │
                    │ stop_script()            │ stop_script()
                    │ (set stopped=T, run=F)  │
                    │                         │
                    └────────────┬────────────┴──────────────┐
                                 │                           │
                                 ▼                           ▼
                     ┌──────────────────────────────────────────┐
                     │  STOPPED                                 │
                     │  running=F, paused=F, stopped=T          │
                     │  (worker idles, no keypresses)           │
                     └──────────────────────────────────────────┘
```

**State transitions:**

| From | To | Trigger | Method |
|------|-----|---------|---------|
| Stopped | Running | start_script() | Launches worker, sets running=T, stopped=F |
| Running | Paused | pause_script() | Sets paused=T; worker skips but stays alive |
| Paused | Running | start_script() | Sets paused=F, running=T; worker resumes |
| Running/Paused | Stopped | stop_script() | Sets running=F, stopped=T, paused=F |
| Stopped | Stopped | stop_script() | No change (idempotent) |

**Worker behavior per state:**

- **Stopped:** Sleeps 0.1s per loop, no keypresses.
- **Running:** Emits keypresses on interval.
- **Paused:** Sleeps 0.1s per loop, no keypresses (but state preserved).

---

## Thread Model

### Main Thread (Tkinter event loop)
- Handles all GUI rendering and widget updates.
- Runs the 150ms UI updater loop.
- Tray event loop (if active) runs in a separate daemon thread.

### Worker Thread (daemon)
- Continuously polls state in a tight loop (50ms sleep).
- Emits keypresses based on interval and mode.
- Increments counters atomically.
- Respects pause/stop conditions without exiting.

### Thread safety
All access to `state` fields is protected by `state.lock`:

```python
with state.lock:
    state.running = True    # Safe atomic read/write
    state.counts["coffee"] += 1
```

**Widget updates:** Always happen from the main thread via `root.after()` callbacks.

---

## Hotkeys Reference

| Hotkey | Action | Method |
|--------|--------|--------|
| F9 | Set active window | App.set_active_window() |
| Delete | Start / Resume | App.start_script() |
| Esc | Pause | App.pause_script() |
| End | Stop | App.stop_script() |
| Page Up | Coffee mode | App.set_mode_coffee() |
| Page Down | Pizza mode | App.set_mode_pizza() |
| Ctrl+Q | Quit application | App.on_quit() |

**Global registration:** All hotkeys are system-wide via the `keyboard` library and work even when the app window is not focused.

---

## Dependencies

All dependencies are listed in `requirements.txt`:

| Package | Version | Purpose |
|---------|---------|---------|
| customtkinter | Latest | Modern Tkinter UI framework with theming |
| pystray | Latest | System tray icon support |
| pillow (PIL) | Latest | Image processing (tray icon resizing) |
| pyautogui | Latest | Cross-platform keyboard/mouse automation |
| keyboard | Latest | Global hotkey registration |
| pywin32 | Latest | Windows API access (win32gui for window targeting) |

**Installation:**
```bash
pip install -r requirements.txt
```

**Windows-specific:** pywin32 requires post-install script:
```bash
python -m pip install --upgrade pywin32
python Scripts/pywin32_postinstall.py -install
```

---

## Preset Configuration

Presets persist colors and interval settings to `auto_order_theme.json` (project root, gitignored).

**Schema:**

```json
{
  "colors": {
    "window_bg": "#0f172a",
    "text": "#e2e8f0",
    "button_active_bg": "#16a34a",
    "button_inactive_bg": "#334155",
    "counter_bg": "#1f2937"
  },
  "interval_seconds": 2.0,
  "interval_mode": "static",
  "interval_min": 1.0,
  "interval_max": 5.0
}
```

**Validation:**

- Colors: Must be valid hex strings (`#RRGGBB`). Missing keys filled from defaults.
- Intervals: Clamped to [0.1, 60.0] seconds. Non-parseable values fall back to defaults.
- Mode: Must be "static" or "variable"; defaults to "static".

**Auto-load:** On app startup, load_preset() is called silently (no dialog if missing).

---

## Configuration

No separate config file is needed. All settings are stored in:

1. **BotState singleton** (runtime, in-memory).
2. **Preset JSON** (persistent, auto_order_theme.json).
3. **Theme module** (hardcoded defaults).

---

## Design Patterns

### Singleton Pattern
`state: BotState()` — Global shared state with thread-safe lock.

### Observer Pattern (Light)
UI updater polls state every 150ms instead of event-driven updates (simpler for automation context).

### Thread-safe Daemon Pattern
Worker thread runs as daemon, automatically cleaned up on app exit.

### Lock-Protected Critical Sections
All state mutations wrapped in `with state.lock:` to prevent race conditions.

---

## Key Assumptions

1. **Windows-only:** Uses win32gui for window targeting; Linux/macOS not supported.
2. **Single bot instance:** No multi-process support; one bot per application instance.
3. **Focused window required:** Keypresses only fire when target window is the foreground window (safety feature).
4. **Preset file location:** `auto_order_theme.json` at project root, not customizable.
5. **No in-game detection:** Bot doesn't validate whether the action was successful; it just sends keypresses.

---

## Future Design Goals

### Robustness
- Add telemetry/logging to file (currently console-only).
- Implement retry logic for failed window targeting.
- Add preset versioning to handle schema changes.

### Scalability
- Support multiple bots/modes simultaneously via separate state objects.
- Decouple worker from UI via message queue (decouples time scale).

### User Experience
- Add pause/resume without counter reset.
- Real-time key feedback (show last keypresses in UI).
- Customizable hotkeys (currently hardcoded).
- Drag-and-drop preset files.

### Testing
- Unit tests for state transitions.
- Mock worker tests without actual keyboard input.
- Integration tests on Club Penguin Journey game windows.

### Automation Framework
- Plugin architecture for custom automation routines.
- Recording and playback of arbitrary keypress sequences.
- Conditional logic (e.g., stop after N iterations).

---

## Entry Points

### For Users
```bash
python main.py
```

### For Developers
- **Add a new hotkey:** Edit `src/hotkeys.py::register()`.
- **Add a UI button:** Add control row in `src/app.py::_build_ui()`.
- **Add a new automation mode:** Extend `src/automation.py::worker()` with new branch for `state.mode`.
- **Customize appearance:** Modify `src/theme.py::DEFAULT_COLORS`.

---

## File Change Checklist

When modifying core modules, ensure:

- **state.py:** Maintain lock around all mutations.
- **app.py:** Keep UI updates in `_ui_updater()` callback or use `root.after()`.
- **automation.py:** Respect pause/stop state; avoid blocking operations.
- **settings.py:** Validate all loaded values; use defaults on parse error.
- **hotkeys.py:** Test hotkey responsiveness; avoid conflicting bindings.
- **theme.py:** Update defaults if adding new color/interval fields.

---

## Glossary

| Term | Definition |
|------|-----------|
| **HWND** | Windows handle; integer identifier for a window. |
| **Daemon thread** | Background thread automatically killed on app exit. |
| **Critical section** | Code block protected by a lock (thread-safe). |
| **Foreground window** | The currently active/focused window in Windows. |
| **Preset** | Saved configuration (colors + intervals) in JSON. |
| **Interval mode** | Static (fixed delay) or Variable (random range delay). |
| **CompactBar** | Minimal floating toolbar for quick access. |
| **Worker** | Daemon thread that emits keypresses on schedule. |

---

## License & Contact

See GitHub repository for license and contact information.

Repository: https://github.com/skizardd/CPJ-Money-Maker
