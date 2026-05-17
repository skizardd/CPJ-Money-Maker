# click_loop_automation.py
# Hotkeys: F9 = set active window · Delete = start · Esc = stop
# Loops clicks endlessly with time-based waits between them.

import time
import threading
import sys
import ctypes
import pyautogui
import keyboard

try:
    import pygetwindow as gw
except Exception:
    gw = None

try:
    import win32gui
    import win32con
except Exception:
    win32gui = None
    win32con = None

# --- DPI awareness (fixes scaling on Windows) ---
if sys.platform.startswith("win"):
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

# --- Config ---
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

# Clicks: t = time since start (s)
CLICKS = [
    {"t": 0.826936, "x": 776, "y": 512, "type": "click", "hold_seconds": None},
    {"t": 4.022007, "x": 1172, "y": 696, "type": "click", "hold_seconds": None},
    {"t": 5.238447, "x": 1205, "y": 977, "type": "click", "hold_seconds": None},
    {"t": 7.118946, "x": 1268, "y": 1103, "type": "hold", "hold_seconds": 0.72613},
    {"t": 10.131969, "x": 1167, "y": 933, "type": "click", "hold_seconds": None},
    {"t": 11.619932, "x": 779, "y": 483, "type": "click", "hold_seconds": None},
    {"t": 14.819932, "x": 1194, "y": 712, "type": "click", "hold_seconds": None},
    {"t": 16.114911, "x": 1206, "y": 981, "type": "click", "hold_seconds": None},
    {"t": 17.938235, "x": 1289, "y": 1073, "type": "hold", "hold_seconds": 0.738728},
    {"t": 20.871323, "x": 1170, "y": 935, "type": "click", "hold_seconds": None},
]

END_WAIT = 2.0  # seconds between loops

# --- State ---
active_window_title = None
active_hwnd = None
stop_event = threading.Event()
runner_thread = None
run_lock = threading.Lock()

# --- Utility ---
def log(msg: str):
    print(msg, flush=True)

def set_active_window():
    """F9: Capture current window for focusing later."""
    global active_hwnd, active_window_title
    if sys.platform.startswith("win") and win32gui is not None:
        try:
            hwnd = win32gui.GetForegroundWindow()
            if hwnd:
                active_hwnd = hwnd
                active_window_title = win32gui.GetWindowText(hwnd)
                log(f"[F9] Active window set: '{active_window_title}'")
                return
        except Exception as e:
            log(f"[F9] Win32 error: {e}")
    if gw:
        w = gw.getActiveWindow()
        if w:
            active_hwnd = getattr(w, "_hWnd", None)
            active_window_title = w.title
            log(f"[F9] Active window set via pygetwindow: '{active_window_title}'")
            return
    log("[F9] Could not detect active window.")

def focus_active_window():
    """Focus saved window safely (no fullscreen pop-out)."""
    if not active_hwnd and not active_window_title:
        return
    if sys.platform.startswith("win") and active_hwnd and win32gui is not None:
        try:
            win32gui.SetForegroundWindow(active_hwnd)
            time.sleep(0.05)
            log("[Focus] Activated via hwnd.")
            return
        except Exception as e:
            log(f"[Focus] hwnd activation failed: {e}")
    if gw and active_window_title:
        try:
            wins = [w for w in gw.getAllWindows() if active_window_title in (w.title or "")]
            if wins:
                wins[0].activate()
                time.sleep(0.05)
                log(f"[Focus] Activated by title: '{wins[0].title}'.")
        except Exception as e:
            log(f"[Focus] title activation failed: {e}")

def responsive_wait(duration: float):
    """Sleep in short chunks so Esc can interrupt."""
    end_time = time.perf_counter() + duration
    while not stop_event.is_set() and time.perf_counter() < end_time:
        time.sleep(min(0.02, end_time - time.perf_counter()))

# --- Main playback logic ---
def perform_clicks():
    """Plays all clicks in order, respecting timing differences."""
    for i, ev in enumerate(CLICKS):
        if stop_event.is_set():
            return

        # Wait time = difference between this click and previous
        if i == 0:
            delay = ev["t"]
        else:
            delay = ev["t"] - CLICKS[i - 1]["t"]
        responsive_wait(delay)

        x, y = ev["x"], ev["y"]
        pyautogui.moveTo(x, y)
        if ev["type"] == "click":
            pyautogui.mouseDown()
            time.sleep(0.05)
            pyautogui.mouseUp()
        elif ev["type"] == "hold":
            hold_dur = float(ev["hold_seconds"]) if ev["hold_seconds"] else 0.05
            pyautogui.mouseDown()
            responsive_wait(hold_dur)
            pyautogui.mouseUp()

    # Wait 2 seconds at end before looping again
    responsive_wait(END_WAIT)

def run_loop():
    focus_active_window()
    log("Starting in 2 seconds… (Esc to stop, move mouse to corner to failsafe)")
    for i in (2, 1):
        if stop_event.is_set():
            return
        log(f"{i}…")
        time.sleep(1)

    stop_event.clear()
    while not stop_event.is_set():
        perform_clicks()

    log("[Loop] Stopped.")

# --- Hotkeys ---
def start_loop(_e=None):
    global runner_thread
    with run_lock:
        if runner_thread and runner_thread.is_alive():
            log("[Delete] Already running.")
            return
        stop_event.clear()
        runner_thread = threading.Thread(target=run_loop, daemon=True)
        runner_thread.start()
        log("[Delete] Started click loop.")

def stop_loop(_e=None):
    stop_event.set()
    log("[Esc] Stop requested.")

# --- Main ---
def main():
    log("Hotkeys:")
    log("  F9 = Set active window (optional)")
    log("  Delete = Start click loop")
    log("  Esc = Stop loop")
    keyboard.on_press_key("f9", lambda e: set_active_window())
    keyboard.on_press_key("delete", start_loop)
    keyboard.on_press_key("esc", stop_loop)

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop_event.set()
        log("Exiting…")

if __name__ == "__main__":
    main()
