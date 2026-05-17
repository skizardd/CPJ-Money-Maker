import time
import threading
import pyautogui
import keyboard
import win32gui
import datetime

# ===== Optional pretty colors =====
try:
    from colorama import init as _colorama_init, Fore, Style
    _colorama_init(autoreset=True)
    _USE_COLOR = True
except Exception:
    _USE_COLOR = False
    class _Dummy:
        def __getattr__(self, _): return ""
    Fore = Style = _Dummy()

# ===== Globals =====
target_window = None
running = False
paused = False
mode = None  # "coffee" or "pizza"
counts = {"coffee": 0, "pizza": 0}
interval_seconds = 5  # press cadence
_state_lock = threading.Lock()


# ===== Pretty printing helpers =====
def _ts():
    return datetime.datetime.now().strftime("%H:%M:%S")

def _wrap(msg, color=None, bold=False):
    if not _USE_COLOR:
        return msg
    start = ""
    if color:
        start += getattr(Fore, color.upper(), "")
    if bold:
        start += Style.BRIGHT
    return f"{start}{msg}{Style.RESET_ALL}"

def log_info(msg):
    print(f"{_wrap('ℹ', 'CYAN', True)} {_ts()}  {msg}")

def log_ok(msg):
    print(f"{_wrap('✔', 'GREEN', True)} {_ts()}  {msg}")

def log_warn(msg):
    print(f"{_wrap('⚠', 'YELLOW', True)} {_ts()}  {msg}")

def log_play(msg):
    print(f"{_wrap('▶', 'GREEN', True)} {_ts()}  {msg}")

def log_pause(msg):
    print(f"{_wrap('⏸', 'YELLOW', True)} {_ts()}  {msg}")

def log_press(msg):
    print(f"{_wrap('⌨', 'MAGENTA', True)} {_ts()}  {msg}")

def _win_title(hwnd):
    try:
        return win32gui.GetWindowText(hwnd) or "(untitled)"
    except Exception:
        return "(unknown)"

def render_status():
    with _state_lock:
        m = mode or "—"
        c_c = counts["coffee"]
        c_p = counts["pizza"]
        r = "Running" if running and not paused else ("Paused" if running and paused else "Stopped")
        tgt = _win_title(target_window) if target_window else "None"
    # Cute status box
    top = _wrap("┌──────────── Status ────────────┐", "CYAN", True)
    mid = _wrap("│", "CYAN", True)
    bot = _wrap("└────────────────────────────────┘", "CYAN", True)
    line1 = f"{mid}  Mode      : {('☕ COFFEE' if m=='coffee' else '🍕 PIZZA' if m=='pizza' else '—')}                      {mid}"
    line2 = f"{mid}  State     : {r:<10}                         {mid}"
    line3 = f"{mid}  Counts    : ☕ {c_c}   |   🍕 {c_p:<5}           {mid}"
    line4 = f"{mid}  Target    : {tgt[:28]:<28} {mid}"
    print(top); print(line1); print(line2); print(line3); print(line4); print(bot)


# ===== Controls =====
def set_active_window():
    """Stores the currently active window handle when F9 is pressed."""
    global target_window
    target_window = win32gui.GetForegroundWindow()
    log_ok("Active window set!")
    render_status()

def set_mode_coffee():
    """Toggle to coffee mode (E then C)."""
    global mode
    with _state_lock:
        mode = "coffee"
    log_info(_wrap("☕ Mode set: COFFEE (E then C)", "GREEN", True))
    render_status()

def set_mode_pizza():
    """Toggle to pizza mode (E then Z)."""
    global mode
    with _state_lock:
        mode = "pizza"
    log_info(_wrap("🍕 Mode set: PIZZA (E then Z)", "YELLOW", True))
    render_status()

def worker():
    """Background worker that presses keys on the chosen cadence if running and not paused."""
    global running, paused, target_window, mode, counts

    last_press = 0.0
    while True:
        with _state_lock:
            _running = running
            _paused = paused
            _mode = mode
            _target = target_window

        if not _running:
            time.sleep(0.1)
            continue

        if (
            not _paused
            and _mode in ("coffee", "pizza")
            and _target is not None
            and _target == win32gui.GetForegroundWindow()
            and (time.time() - last_press) >= interval_seconds
        ):
            if _mode == "coffee":
                pyautogui.press("e")
                pyautogui.press("c")
                with _state_lock:
                    counts["coffee"] += 1
                    n = counts["coffee"]
                log_press(_wrap(f"Pressed E then C - [ {n} ]", "MAGENTA", True))
            elif _mode == "pizza":
                pyautogui.press("e")
                pyautogui.press("z")
                with _state_lock:
                    counts["pizza"] += 1
                    n = counts["pizza"]
                log_press(_wrap(f"Pressed E then Z - [ {n} ]", "MAGENTA", True))

            last_press = time.time()

        time.sleep(0.05)

def start_script():
    """Start or resume the worker loop."""
    global running, paused
    with _state_lock:
        if not running:
            running = True
            paused = False
            threading.Thread(target=worker, daemon=True).start()
            log_play("Script started")
        else:
            paused = False
            log_play("Script resumed")
    render_status()

def pause_script():
    """Pause the worker loop (does not stop the thread)."""
    global paused
    with _state_lock:
        paused = True
    log_pause("Script paused")
    render_status()


# ===== Key bindings =====
keyboard.add_hotkey("f9", set_active_window)        # lock target window
keyboard.add_hotkey("delete", start_script)         # start/resume
keyboard.add_hotkey("esc", pause_script)            # pause

keyboard.add_hotkey("page up", set_mode_coffee)     # Coffee mode
keyboard.add_hotkey("page down", set_mode_pizza)    # Pizza mode

# ===== Banner & help =====
print(_wrap("╔══════════════════════════════════════╗", "CYAN", True))
print(_wrap("║   Auto-Order Helper: Coffee & Pizza  ║", "CYAN", True))
print(_wrap("╚══════════════════════════════════════╝", "CYAN", True))
print(_wrap("Controls:", "WHITE", True))
print("  [F9]        Set active window (target)")
print("  [Delete]    Start / Resume")
print("  [Esc]       Pause")
print("  [Page Up]   Mode: Coffee (E then C)")
print("  [Page Down] Mode: Pizza  (E then Z)")
print("  [Ctrl+Q]    Exit")

render_status()

# Keep the script alive until emergency exit
keyboard.wait("ctrl+q")
log_warn("Exiting…")
