# ai_typer_clicker_hotkeys.py
# F9 = set active window · Delete = start · Esc = stop

import time
import threading
import sys
import ctypes
import pyautogui
import keyboard

# Optional helpers (Windows focus)
try:
    import pygetwindow as gw
except Exception:
    gw = None

try:
    import win32gui
except Exception:
    win32gui = None

# --- DPI awareness for accurate coords on Windows ---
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

# --- Safety & constants ---
pyautogui.FAILSAFE = True   # move mouse to a corner to abort
pyautogui.PAUSE = 0

START_NUM = 573
CLICK1 = (1138, 1196)
CLICK2 = (1282, 711)

WAIT_AFTER_CLICK1 = 0.1
WAIT_AFTER_ENTER  = 0.2
WAIT_AFTER_CLICK2 = 0.1

# --- State ---
active_hwnd = None
active_title = None
stop_event = threading.Event()
runner_thread = None
run_lock = threading.Lock()

def log(msg: str):
    print(msg, flush=True)

def set_active_window():
    """F9: capture the current foreground window so we can activate it before starting."""
    global active_hwnd, active_title
    if sys.platform.startswith("win") and win32gui is not None:
        try:
            hwnd = win32gui.GetForegroundWindow()
            if hwnd:
                active_hwnd = hwnd
                active_title = win32gui.GetWindowText(hwnd)
                log(f"[F9] Active window set: '{active_title or 'unknown'}'")
                return
        except Exception as e:
            log(f"[F9] Win32 error: {e}")
    if gw:
        w = gw.getActiveWindow()
        if w:
            active_hwnd = getattr(w, "_hWnd", None)
            active_title = w.title
            log(f"[F9] Active window set via pygetwindow: '{active_title}'")
            return
    log("[F9] Could not detect active window.")

def focus_active_window():
    """Bring saved window to front without restoring (fullscreen-safe)."""
    if not active_hwnd and not active_title:
        return
    if sys.platform.startswith("win") and win32gui and active_hwnd:
        try:
            win32gui.SetForegroundWindow(active_hwnd)  # don't call ShowWindow(SW_RESTORE)
            time.sleep(0.05)
            log("[Focus] Activated saved window (hwnd).")
            return
        except Exception as e:
            log(f"[Focus] hwnd activation failed: {e}")
    if gw and active_title:
        try:
            wins = [w for w in gw.getAllWindows() if active_title in (w.title or "")]
            if wins:
                wins[0].activate()
                time.sleep(0.05)
                log(f"[Focus] Activated by title: '{wins[0].title}'.")
        except Exception as e:
            log(f"[Focus] title activation failed: {e}")

def responsive_sleep(seconds: float):
    end = time.perf_counter() + max(0.0, seconds)
    while not stop_event.is_set() and time.perf_counter() < end:
        time.sleep(min(0.02, end - time.perf_counter()))

def loop_body():
    """One full iteration of your sequence, then increment the number."""
    n = START_NUM
    log("Starting in 2 seconds… (Esc to stop)")
    for i in (2, 1):
        if stop_event.is_set(): return
        log(f"{i}…")
        time.sleep(1)

    focus_active_window()

    while not stop_event.is_set():
        # click (1138,1196)
        pyautogui.moveTo(*CLICK1)
        pyautogui.click()
        responsive_sleep(WAIT_AFTER_CLICK1)

        # type !ai <n> and print it
        msg = f"!ai {n}"
        pyautogui.typewrite(msg, interval=0)
        log(f"Typed: {msg}")

        # press Enter, wait 0.2s
        pyautogui.press("enter")
        responsive_sleep(WAIT_AFTER_ENTER)

        # click (1282,711), wait 0.1s
        pyautogui.moveTo(*CLICK2)
        pyautogui.click()
        responsive_sleep(WAIT_AFTER_CLICK2)

        n += 1  # next number

def start_hotkey(_e=None):
    global runner_thread
    with run_lock:
        if runner_thread and runner_thread.is_alive():
            log("[Delete] Already running.")
            return
        stop_event.clear()
        runner_thread = threading.Thread(target=loop_body, daemon=True)
        runner_thread.start()
        log("[Delete] Started.")

def stop_hotkey(_e=None):
    stop_event.set()
    log("[Esc] Stop requested.")

def main():
    log("Hotkeys: F9=set active window · Delete=start · Esc=stop")
    keyboard.on_press_key("f9", lambda e: set_active_window())
    keyboard.on_press_key("delete", start_hotkey)
    keyboard.on_press_key("esc", stop_hotkey)

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop_event.set()
        log("Exiting…")

if __name__ == "__main__":
    main()
