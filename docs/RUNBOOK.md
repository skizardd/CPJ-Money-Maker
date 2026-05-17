# CPJ Money Maker — Operational Runbook

**Last Updated:** May 2026

---

## Table of Contents

1. [Purpose & Scope](#purpose--scope)
2. [System Requirements](#system-requirements)
3. [Prerequisites](#prerequisites)
4. [Installation](#installation)
5. [Running the Application](#running-the-application)
6. [UI Controls & Features](#ui-controls--features)
7. [Global Hotkeys](#global-hotkeys)
8. [Operating Procedures](#operating-procedures)
9. [Interval Modes](#interval-modes)
10. [Compact Mode](#compact-mode)
11. [Settings & Presets](#settings--presets)
12. [System Tray Behavior](#system-tray-behavior)
13. [Troubleshooting](#troubleshooting)
14. [Project Layout](#project-layout)
15. [Development Workflow](#development-workflow)
16. [Known Limitations](#known-limitations)
17. [Architecture Overview](#architecture-overview)

---

## Purpose & Scope

**CPJ Money Maker** is a Windows desktop automation utility designed for Club Penguin Journey gameplay. The bot automates repetitive ordering workflows by pressing two-key sequences on a configurable timer:

- **Coffee Mode:** Presses `E` then `C` to order coffee
- **Pizza Mode:** Presses `E` then `Z` to order pizza

The application provides a graphical user interface (GUI) with real-time counters, global hotkey support, system tray integration, and configurable preset themes.

**Scope:**
- Windows 10/11 systems only
- Python 3.10+ runtime
- Keyboard automation via `pyautogui` and `keyboard` libraries
- Window targeting via `pywin32` (win32gui)
- GUI built with CustomTkinter (modern dark-themed Tkinter wrapper)
- System tray integration via `pystray`

---

## System Requirements

| Requirement | Specification |
|---|---|
| **Operating System** | Windows 10 (build 19045) or Windows 11 |
| **Python Version** | 3.10 or later |
| **RAM** | 256 MB minimum (typically uses <50 MB) |
| **Disk Space** | ~500 MB for virtual environment + dependencies |
| **Administrator Access** | Recommended (required for global hotkeys) |

---

## Prerequisites

1. **Python Installation**
   - Download and install Python 3.10+ from [python.org](https://www.python.org)
   - During installation, ensure "Add Python to PATH" is checked
   - Verify installation: `python --version`

2. **Git** (optional, for cloning the repository)
   - Download from [git-scm.com](https://git-scm.com)

3. **Administrator Privileges** (recommended)
   - Global hotkey registration may require admin rights
   - Consider running PowerShell as Administrator

4. **Target Application**
   - Club Penguin Journey must be installed and runnable
   - Window must be focusable and accept keyboard input

---

## Installation

### Step 1: Clone or Download the Repository

Using Git:
```powershell
git clone https://github.com/skizardd/CPJ-Money-Maker.git
cd CPJ-Money-Maker
```

Or download the ZIP and extract it.

### Step 2: Create Virtual Environment

```powershell
py -m venv .venv
```

### Step 3: Activate Virtual Environment

**Windows PowerShell:**
```powershell
.\.venv\Scripts\Activate.ps1
```

**Windows Command Prompt:**
```cmd
.venv\Scripts\activate.bat
```

**Note:** If you see an execution policy error in PowerShell, run:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Step 4: Install Dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**Dependencies installed:**

| Package | Purpose |
|---|---|
| `customtkinter` | Modern dark-themed GUI framework |
| `pystray` | System tray integration |
| `pillow` | Image handling (for tray icon) |
| `pyautogui` | Keyboard/mouse automation |
| `keyboard` | Global hotkey registration |
| `pywin32` | Windows API (win32gui for window targeting) |

### Step 5: Verify Installation

```powershell
python -c "import customtkinter, pystray, pyautogui, keyboard; print('All dependencies loaded successfully')"
```

---

## Running the Application

### Basic Startup

```powershell
python main.py
```

The application window will appear with default settings.

### Running as Administrator

To ensure global hotkeys work reliably:

**Option A:** Run PowerShell as Administrator, then:
```powershell
cd C:\Users\skiz\PycharmProjects\CPJ-Money-Maker
.\.venv\Scripts\Activate.ps1
python main.py
```

**Option B:** Create a shortcut that runs as admin:
1. Right-click desktop → New → Shortcut
2. Target: `powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "cd C:\Users\skiz\PycharmProjects\CPJ-Money-Maker; .\.venv\Scripts\Activate.ps1; python main.py"`
3. Right-click shortcut → Properties → Advanced → Check "Run as administrator"

### Expected Output

On successful launch:
- GUI window appears with title "CPJ Money Maker"
- Main window shows mode selection (☕ Coffee / 🍕 Pizza), start/pause/stop buttons, and settings button
- System tray icon appears (if system tray is visible)
- Console prints debug messages (no errors expected)

---

## UI Controls & Features

### Main Window Layout

The primary application window contains the following interactive elements:

#### Control Buttons

| Button/Control | Symbol | Function | Keyboard Shortcut |
|---|---|---|---|
| **Set Window** | - | Captures the currently focused window as the automation target | F9 |
| **Start** | ▶ | Begin automation or resume from pause | Delete |
| **Pause** | ⏸ | Pause keypresses (worker thread remains active) | Esc |
| **Stop** | ■ | Hard stop — resets running state and clears mode | End |
| **Settings** | ⚙ | Open theme/preset customization dialog | (Mouse only) |
| **Compact** | ⬡ | Toggle compact floating toolbar mode | (Mouse only) |

#### Mode Selection

| Button | Function | Keyboard Shortcut |
|---|---|---|
| **☕ Coffee** | Select E→C mode | Page Up |
| **🍕 Pizza** | Select E→Z mode | Page Down |

#### Counters & Display

| Element | Purpose |
|---|---|
| Coffee Counter | Displays number of successful E→C sequences pressed |
| Pizza Counter | Displays number of successful E→Z sequences pressed |
| **Reset** Button | Reset both counters to 0 (does not affect running state) |

#### Status Indicators

- **Mode Display:** Shows selected mode (Coffee/Pizza) or "Not Set" if no mode selected
- **Window Title:** Changes to reflect running/paused/stopped state
- **Tray Icon:** Updates to reflect current automation status

---

## Global Hotkeys

Global hotkeys allow control of the application without clicking the GUI. These work even when other applications are in focus.

### Hotkey Reference

| Hotkey | Action | State Requirement |
|---|---|---|
| **F9** | Set active window | Requires active window in foreground |
| **Delete** | Start / Resume | Works from paused or stopped state |
| **Esc** | Pause | Only works if automation is running |
| **End** | Stop | Works from running or paused state |
| **Page Up** | Coffee mode | Can be set anytime |
| **Page Down** | Pizza mode | Can be set anytime |
| **Ctrl+Q** | Quit application | Works anytime (no confirmation) |

### Hotkey Behavior Notes

- Hotkeys require **administrator privileges** to register globally
- If running without admin, hotkeys may not work
- Hotkeys are registered on startup and unregistered on exit
- Multiple keypresses of the same hotkey are safe (idempotent)
- Hotkey conflicts with other applications may occur (check running applications)

---

## Operating Procedures

### Standard Workflow

**Goal:** Automate coffee or pizza ordering in Club Penguin Journey.

#### Procedure 1: Quick Start (Keyboard-Heavy)

1. **Launch Application**
   ```powershell
   python main.py
   ```

2. **Focus Game Window**
   - Click on the Club Penguin Journey window to bring it to foreground

3. **Set Target Window**
   - Press **F9** (or click "Set Window" button)
   - Application captures the currently focused window

4. **Select Mode**
   - Press **Page Up** for Coffee mode (or click ☕ button)
   - Or press **Page Down** for Pizza mode (or click 🍕 button)

5. **Start Automation**
   - Press **Delete** (or click ▶ Start button)
   - Bot begins pressing key sequences at configured interval

6. **Monitor Progress**
   - Check counter in GUI or glance at tray icon
   - Window remains responsive; can minimize to tray

7. **Pause (Optional)**
   - Press **Esc** to pause keypresses (worker thread continues, can resume quickly)

8. **Stop Automation**
   - Press **End** (or click ■ Stop button)
   - Clears running state; must press Delete again to restart

9. **Quit Application**
   - Press **Ctrl+Q** (or close window → right-click tray → Quit)

#### Procedure 2: GUI-Heavy (Mouse-Based)

1. **Launch:** `python main.py`
2. **Click "Set Window"** → Focus Club Penguin window → Click "Set Window" again
3. **Click ☕ Coffee** or **🍕 Pizza**
4. **Click ▶ Start**
5. **Close main window** → Right-click tray icon → "Restore" or continue
6. **To stop:** Right-click tray → "Restore" → Click ■ Stop or ⏸ Pause

#### Procedure 3: Compact Mode Workflow

1. Launch and configure as in Procedure 1 (steps 1–4)
2. **Click ⬡ Compact** button
3. Main window hides; small floating toolbar appears at top-right
4. Click icons on toolbar to pause (⏸) / resume (▶) / stop (⏹)
5. **Click ⛶** (restore icon on toolbar) to show main window again

---

## Interval Modes

The bot supports two timing strategies for pressing key sequences.

### Static Interval Mode

**Definition:** Keypresses occur at a fixed, regular interval.

**Configuration:**
- Default interval: `2.0` seconds
- Configurable via Settings dialog → "Interval Seconds" slider

**Behavior:**
- Press sequence once every N seconds
- Precise and predictable
- May trigger detection systems if interval appears "too regular"

**Use Case:**
- Reliable, steady farming
- Known server tick rates
- When regularity is desired

**Example Timeline (2.0 second interval):**
```
Time  0.0s: Press E→C (Coffee press #1)
Time  2.0s: Press E→C (Coffee press #2)
Time  4.0s: Press E→C (Coffee press #3)
...
```

### Variable Interval Mode

**Definition:** Keypresses occur after a random delay between configurable minimum and maximum bounds.

**Configuration:**
- Default range: `1.0s` (min) to `5.0s` (max)
- Configurable via Settings → "Min Interval" and "Max Interval" sliders

**Behavior:**
- After each press, delay is randomized within [min, max]
- Humanizes timing to avoid detection
- Creates unpredictable pattern

**Use Case:**
- Anti-bot evasion
- Simulating natural human behavior
- Long-duration unattended farming

**Example Timeline (1.0–5.0s range):**
```
Time  0.0s: Press E→C (Press #1)
Time  3.2s: Press E→C (Press #2, delayed 3.2s)
Time  6.5s: Press E→C (Press #3, delayed 3.3s)
Time  8.1s: Press E→C (Press #4, delayed 1.6s)
...
```

### Switching Modes

1. Open Settings dialog (⚙ button)
2. Toggle "Variable Interval" checkbox
3. If Variable is enabled, adjust Min/Max sliders
4. Click "Save Preset" to persist (optional)
5. Close Settings dialog

---

## Compact Mode

**Compact Mode** provides a minimal floating toolbar for unobtrusive operation.

### Toggling Compact Mode

- Click **⬡ Compact** button in main window, OR
- Compact mode auto-activates when main window is minimized (configurable)

### Compact Toolbar Features

| Element | Description |
|---|---|
| **Position** | Fixed at top-right of screen |
| **Size** | 280 × 56 pixels (width × height) |
| **Always on Top** | Yes; toolbar remains visible above other windows |
| **Draggable** | Click and drag the ⠿ grip handle to reposition |
| **Icon Buttons** | 5 quick-access buttons (see below) |

### Compact Toolbar Buttons

| Icon | Function | Equivalent Hotkey |
|---|---|---|
| **☕** | Select Coffee mode | Page Up |
| **🍕** | Select Pizza mode | Page Down |
| **▶** | Start / Resume | Delete |
| **⏸** | Pause | Esc |
| **⏹** | Stop | End |

### Additional Compact Controls

| Control | Action |
|---|---|
| **⛶ Restore icon** (far right) | Unhide main window and exit compact mode |
| **Right-click toolbar** | Context menu (Restore / Quit) |
| **Drag ⠿ grip** | Move toolbar to different screen position |

### When to Use Compact Mode

- **Minimal screen real estate:** Tiling multiple applications
- **Unattended operation:** Reduce visual footprint
- **Long-duration farming:** Maintain access to hotkeys while main window is hidden
- **Secondary monitor:** Park toolbar on unused monitor
- **Kiosk-mode farming:** Application runs in background

---

## Settings & Presets

The **Settings** dialog allows customization of UI theme colors and timing intervals, with preset save/load functionality.

### Opening Settings

1. Click **⚙ Settings** button in main window, OR
2. (Future hotkey integration TBD)

### Settings Dialog Sections

#### Color Customization

| Color Picker | Controls | Default |
|---|---|---|
| **Primary Color** | Main button and accent color | Dark Blue |
| **Secondary Color** | Hover states and borders | Light Blue |
| **Background Color** | Window and panel backgrounds | Dark Gray |
| **Text Color** | Labels and counter text | White |
| **Accent Color** | Highlights and progress indicators | Cyan |

**Color Picker Behavior:**
- Click color swatch to open system color picker
- Select any RGB color
- Changes apply immediately in main window

#### Interval Settings

| Setting | Type | Default | Range |
|---|---|---|---|
| **Interval Mode** | Checkbox | Static | Static / Variable |
| **Interval Seconds** | Slider | 2.0 | 0.1 — 10.0 |
| **Min Interval** | Slider | 1.0 | 0.1 — 10.0 |
| **Max Interval** | Slider | 5.0 | 0.1 — 10.0 |

**Validation Rules:**
- Min Interval must be ≤ Max Interval
- Interval Seconds applies only in Static mode
- Changes take effect immediately when mode resumes

#### Preset Buttons

| Button | Action |
|---|---|
| **Save Preset** | Write current colors + intervals to `auto_order_theme.json` (project root) |
| **Load Preset** | Read `auto_order_theme.json` and restore colors + intervals (if file exists) |
| **Reset Defaults** | Restore factory defaults (does not modify `auto_order_theme.json`) |

### Preset File Format

**File:** `auto_order_theme.json` (auto-created in project root)

**Schema:**
```json
{
  "colors": {
    "primary": "#RGB_HEX",
    "secondary": "#RGB_HEX",
    "background": "#RGB_HEX",
    "text": "#RGB_HEX",
    "accent": "#RGB_HEX"
  },
  "interval_mode": "static|variable",
  "interval_seconds": 2.0,
  "interval_min": 1.0,
  "interval_max": 5.0
}
```

**Persistence:**
- Preset is gitignored (not tracked in version control)
- Auto-loaded on application startup if present
- Useful for team configurations or personal preferences

### Settings Dialog Tips

- **Preview colors in real-time** by adjusting sliders while dialog is open
- **Use Load Preset** to quickly switch between farming and casual modes
- **Save Preset after tuning** to avoid re-entering custom values
- **Reset Defaults** if UI becomes visually corrupt

---

## System Tray Behavior

CPJ Money Maker integrates with the Windows system tray for unobtrusive operation.

### Tray Icon

**Icon:** Appears in system tray (bottom-right taskbar)

**Visual States:**
- **Idle (Stopped):** Grayscale icon
- **Running:** Colored icon with spinner animation
- **Paused:** Colored icon, no animation
- **Error:** Red icon with warning indicator

### Tray Menu (Right-Click Context Menu)

| Option | Action | Result |
|---|---|---|
| **Restore** | Show main window | Brings GUI to foreground; exits compact mode if active |
| **Pause** | Pause automation | Keypresses stop; worker thread continues |
| **Resume** | Resume from pause | Resumes keypress automation |
| **Stop** | Hard stop | Stops automation; resets running state |
| **Quit** | Exit application | Gracefully closes; unregisters hotkeys |

### Tray Behavior

- **Minimize vs. Close:** Closing the main window (X button) minimizes to tray; it does **not** exit the application
- **Taskbar:** Application may or may not appear in taskbar while minimized (configurable per Windows settings)
- **Always Visible:** Tray icon persists even when main window is hidden

### Tooltip

Hovering over the tray icon displays:
```
CPJ Money Maker - [STATUS]
Coffee: X | Pizza: Y
Mode: [Mode Name]
```

---

## Troubleshooting

### Common Issues & Solutions

| Issue | Symptoms | Cause | Solution |
|---|---|---|---|
| **ModuleNotFoundError on launch** | `No module named 'customtkinter'` | Dependencies not installed | Run `python -m pip install -r requirements.txt` in activated venv |
| **Hotkeys not working** | F9, Delete, Esc, etc. don't register | Missing admin privileges | Run application as Administrator |
| **Bot not pressing keys** | Window title updates but no keypresses occur | Target window not set or not focused | Press F9, ensure game window is in foreground, verify it can accept keyboard input |
| **Keypress latency high** | Keys register but with noticeable delay | System load or slow hardware | Reduce interval seconds (lower = faster), check background processes, restart bot |
| **GUI window unresponsive** | Clicking buttons has no effect | Worker thread crash or deadlock | Restart application; check console for tracebacks |
| **Compact toolbar stuck / not visible** | Cannot find or unhide floating toolbar | Window off-screen or minimized | Restart application or use Alt+Tab to find window |
| **Preset not loading** | Settings dialog shows defaults; "Load" button does nothing | Preset file corrupted or missing | Delete `auto_order_theme.json`, create new preset using "Save Preset" |
| **Windows Defender/Antivirus flags bot** | Antivirus quarantines or blocks exe | Keyboard automation triggers detection heuristics | Whitelist Python.exe and project directory in antivirus settings; use scheduled scans |
| **Application crashes on startup** | Immediate exception/traceback | Incompatible Python version or missing system DLLs | Ensure Python 3.10+; reinstall pywin32: `pip install --force-reinstall pywin32` |
| **Tray icon not appearing** | No icon in system tray | System tray feature unsupported on this system | This is expected on some configurations; use main window or taskbar instead |

### Diagnostic Steps

1. **Check Python version:**
   ```powershell
   python --version
   ```
   Expected: `Python 3.10.x` or higher

2. **Verify environment:**
   ```powershell
   python -c "import sys; print(sys.executable)"
   ```
   Should point to `.venv\Scripts\python.exe`

3. **Test dependencies:**
   ```powershell
   python -c "import customtkinter, pystray, pyautogui, keyboard, win32gui; print('OK')"
   ```

4. **Run with verbose logging:**
   ```powershell
   python main.py --verbose  # (if supported)
   ```

5. **Check system logs:**
   - Windows Event Viewer: Application logs for exceptions
   - PyCharm debugger output (if running in IDE)

### Reporting Issues

When reporting a bug:
1. Note the exact error message (copy from console)
2. State OS version and Python version
3. List installed dependencies: `pip list`
4. Describe steps to reproduce
5. Attach console output / screenshots

---

## Project Layout

The project is organized into logical modules for maintainability and extensibility.

```
CPJ-Money-Maker/
├── main.py                          Entry point (initializes App)
├── requirements.txt                 Python dependencies
├── README.md                        Quick-start guide
├── .gitignore                       Git exclusions (includes auto_order_theme.json)
├── auto_order_theme.json            (Generated) User preset file
│
├── assets/
│   └── tray_icon.png               PNG image for system tray icon
│
├── docs/
│   ├── RUNBOOK.md                  (This file) Operational guide
│   └── ARCHITECTURE.md             Technical design document
│
├── src/                            Core application modules
│   ├── __init__.py
│   ├── state.py                   Shared BotState dataclass + global state object
│   ├── theme.py                   CTk appearance settings + color defaults
│   ├── window_targeting.py        win32gui helpers for window capture/focus
│   ├── settings.py                Preset save/load (JSON I/O)
│   ├── automation.py              Worker thread (key pressing loop)
│   ├── hotkeys.py                 Global hotkey registration + callbacks
│   └── app.py                     CustomTkinter GUI implementation
│
├── other_bots/                    Legacy automation scripts (not part of main app)
│   ├── dance/                     Dance bot for Club Penguin
│   ├── ordering/                  Order bot variants
│   ├── mini_bots/                 Miscellaneous mini utilities
│   ├── tools/                     Utility scripts
│   └── data/                      Reference data
│
├── .idea/                         PyCharm IDE settings (gitignored)
├── .venv/                         Python virtual environment (gitignored)
└── .vscode/                       VS Code settings (optional)
```

### Module Descriptions

#### `state.py`
- **Purpose:** Centralized state management
- **Exports:** `BotState` dataclass, global `state` instance
- **Key Fields:** `target_window`, `running`, `paused`, `mode`, `counts`, `interval_*`, `lock`
- **Thread Safety:** Uses `threading.Lock` for concurrent access

#### `theme.py`
- **Purpose:** UI theming and appearance
- **Exports:** Color defaults, CTk configuration functions
- **Responsibilities:** Set CustomTkinter appearance mode, manage color palette

#### `window_targeting.py`
- **Purpose:** Windows API integration
- **Exports:** Functions to get active window, set target, check window focus
- **Dependencies:** `win32gui` (from pywin32)

#### `settings.py`
- **Purpose:** Preset persistence
- **Exports:** Functions to load/save JSON preset file
- **File:** Reads/writes `auto_order_theme.json`

#### `automation.py`
- **Purpose:** Worker thread for automation
- **Exports:** `AutomationWorker` class (runs in background thread)
- **Responsibilities:** Press keys at configured interval, respect pause/stop signals

#### `hotkeys.py`
- **Purpose:** Global hotkey registration
- **Exports:** Functions to register/unregister hotkey handlers
- **Dependencies:** `keyboard` library

#### `app.py`
- **Purpose:** Main GUI application
- **Exports:** `App` class (initializes all subcomponents)
- **Responsibilities:** Create main window, wire UI callbacks, manage lifecycle

---

## Development Workflow

This section is for contributors maintaining or extending the application.

### Branch Strategy

**Naming Convention:**
```
feature/<description>      New features or enhancements
bugfix/<description>       Bug fixes
docs/<description>         Documentation updates
refactor/<description>     Code restructuring (no behavior change)
test/<description>         Tests or test infrastructure
```

**Example branches:**
- `feature/preset-auto-export`
- `bugfix/hotkey-admin-check`
- `docs/update-runbook`

### Development Setup

```powershell
# Clone repo
git clone https://github.com/skizardd/CPJ-Money-Maker.git
cd CPJ-Money-Maker

# Create virtual environment
py -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies + dev tools
python -m pip install -r requirements.txt
python -m pip install pytest pylint black  # (Optional dev dependencies)

# Create feature branch
git checkout -b feature/my-feature

# Make changes
# ... edit files ...

# Run tests (if applicable)
pytest tests/
```

### Code Style

- **Formatter:** Black (or autopep8)
- **Linter:** Pylint or Flake8
- **Type Hints:** Encouraged (Python 3.10+ supports modern syntax)
- **Docstrings:** Module, class, and function docstrings required for public APIs

### Testing Checklist

Before submitting a pull request, verify these behaviors:

- [ ] Application launches without errors: `python main.py`
- [ ] Set Window (F9) captures the focused window
- [ ] Coffee mode (Page Up) selects E→C
- [ ] Pizza mode (Page Down) selects E→Z
- [ ] Start (Delete) begins automation with visible counter increment
- [ ] Pause (Esc) halts keypresses while keeping worker alive
- [ ] Resume from pause increments counter again
- [ ] Stop (End) hard-stops automation
- [ ] Compact mode (⬡) toggles toolbar visibility
- [ ] Compact toolbar buttons function correctly
- [ ] Tray icon appears and right-click menu works
- [ ] Minimize to tray doesn't close application
- [ ] Settings dialog opens; color changes apply immediately
- [ ] Preset Save/Load/Reset buttons work
- [ ] Hotkeys work (requires admin privileges)
- [ ] Ctrl+Q exits cleanly
- [ ] No exceptions in console

### Commit Message Format

```
<type>(<scope>): <subject>

<body>

<footer>
```

**Example:**
```
feat(automation): add configurable key sequences

Allow users to customize E→C and E→Z sequences via settings dialog.
Requires update to state.py and settings.py to store key sequences.

Closes #42
```

**Types:** `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`

### Pull Request Process

1. Create feature branch from `main`
2. Make atomic, well-tested commits
3. Ensure all tests pass
4. Open PR with clear description and checklist
5. Request review from maintainer
6. Address feedback and re-request review
7. Maintainer merges and deletes branch

---

## Known Limitations

### Technical Limitations

| Limitation | Impact | Workaround |
|---|---|---|
| **Windows-only** | Cannot run on macOS or Linux | Dual-boot or use VM; consider cross-platform refactor |
| **Keyboard-driven** | Cannot perform GUI clicks or mouse movements | Extend with `pyautogui` mouse support if needed |
| **win32gui dependency** | Requires Windows system calls | Abstracted in `window_targeting.py`; not portable |
| **Global hotkeys require admin** | Non-admin users cannot use hotkeys | Run application as Administrator or use GUI buttons |
| **Foreground window only** | Bot only sends keys when target window is active | Prevents unintended key presses in wrong window; user must keep game visible |
| **No persistence of counters** | Counters reset on application restart | Consider adding counter persistence to settings file |
| **Single target window** | Can only automate one window at a time | Extend state.py to support multiple targets (future) |

### UI/UX Limitations

| Limitation | Impact | Workaround |
|---|---|---|
| **No command-line arguments** | Cannot launch with preset or mode via CLI | Add argparse support in `main.py` if needed |
| **Fixed compact toolbar position** | Toolbar may cover important UI elements | Drag toolbar to different screen position; remember position in future |
| **No logging to file** | Cannot debug issues after-the-fact | Redirect stdout/stderr to file: `python main.py > bot.log 2>&1` |
| **Limited error recovery** | Unhandled exceptions may crash application | Implement global exception handler with retry logic |

### Behavioral Limitations

| Limitation | Impact | Workaround |
|---|---|---|
| **No detection evasion** | Bot may trigger anti-bot mechanisms | Use Variable Interval mode with wide range; add random delays between sequences |
| **No adaptive timing** | Cannot adjust interval based on server response | Implement server-side event detection (advanced) |
| **No session persistence** | Bot does not remember session state across restarts | Add login automation if game requires reauthentication |
| **No network awareness** | Bot continues pressing keys if connection drops | Implement connectivity check or server ping before keypress |

### Performance Considerations

- **CPU Usage:** Typically <2% during automation (polling-based, not event-driven)
- **Memory Usage:** ~40-60 MB for runtime + dependencies
- **Keyboard Polling:** Global hotkey registration uses system-level polling; may slightly increase CPU under heavy load
- **GUI Responsiveness:** Main thread handles UI; worker thread handles automation (threading.Thread); no async/await

---

## Architecture Overview

This section provides a high-level technical architecture for developers.

### Design Patterns

#### Model-View-Controller (MVC)

```
Model (state.py)
    ↓
View (app.py - GUI)
    ↓
Controller (automation.py, hotkeys.py)
```

- **Model:** `BotState` holds all application state
- **View:** CustomTkinter GUI renders state and accepts input
- **Controller:** Automation worker and hotkey handlers modify state

#### Thread Safety

```
Main Thread (GUI)
    └─ Reads/writes state.BotState (protected by Lock)
    └─ Spawns Worker Thread for automation

Worker Thread (automation.py)
    └─ Runs in loop while running=True
    └─ Respects pause flag
    └─ Acquires lock before state changes
```

#### Separation of Concerns

| Module | Responsibility |
|---|---|
| `state.py` | Single source of truth for application state |
| `theme.py` | Appearance and theming (independent of business logic) |
| `window_targeting.py` | Windows API abstraction |
| `settings.py` | File I/O for presets |
| `automation.py` | Business logic: key pressing loop |
| `hotkeys.py` | Global input event handling |
| `app.py` | GUI orchestration and callbacks |

### Data Flow

```
User Input (hotkeys, button clicks)
    ↓
Callback Handler (hotkeys.py, app.py)
    ↓
State Mutation (state.BotState)
    ↓
Worker Thread Polls State (automation.py)
    ↓
Keypress Action (pyautogui.press)
    ↓
Counter Update (state.counts)
    ↓
GUI Refresh (CTk widgets updated via polling)
```

### Dependency Graph

```
main.py
└── app.py
    ├── state.py (shared state)
    ├── theme.py (appearance)
    ├── automation.py (worker thread)
    │   ├── state.py
    │   └── window_targeting.py (pyautogui, keyboard)
    ├── hotkeys.py (keyboard library)
    │   └── state.py
    ├── settings.py (JSON I/O)
    │   └── state.py
    └── window_targeting.py (win32gui)
```

### Thread Model

**Main Thread:**
- Runs CustomTkinter event loop
- Processes GUI events (button clicks, hotkey callbacks)
- Updates state and triggers worker thread

**Worker Thread:**
- Spawned on Start button click
- Runs automation loop: sleep → acquire lock → press keys → release lock
- Exits on Stop signal

**Synchronization:**
- `threading.Lock` protects `BotState` against concurrent modification
- Pause/Resume/Stop use atomic boolean flags (`paused`, `running`, `stopped`)

### Extension Points

Future enhancements can leverage these extension points:

1. **New automation modes:** Add to `automation.py` worker loop
2. **Additional hotkeys:** Extend `hotkeys.py` registration
3. **UI themes:** Extend `theme.py` color presets
4. **Persistence:** Extend `settings.py` to save counters, window position
5. **Logging:** Add file-based or cloud logging to `automation.py`
6. **Network integration:** Add server-side checks before keypress

---

## Appendix: Environment Variables

None currently defined. Future use cases:

- `CPJ_DEBUG=1` for verbose logging
- `CPJ_ADMIN_MODE=1` to force admin checks
- `CPJ_HOTKEYS_DISABLED=1` to disable hotkey registration

---

## Support & Resources

| Resource | Link |
|---|---|
| GitHub Repository | https://github.com/skizardd/CPJ-Money-Maker |
| Issues & Bug Reports | https://github.com/skizardd/CPJ-Money-Maker/issues |
| Python Documentation | https://docs.python.org/3.10/ |
| CustomTkinter Docs | https://github.com/TomSchimansky/CustomTkinter |
| PyAutoGUI Docs | https://pyautogui.readthedocs.io |

---

**Document Version:** 1.0  
**Last Reviewed:** May 2026  
**Author:** Development Team  
**Status:** Active
