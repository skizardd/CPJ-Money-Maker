# filename: t_click_alternator.py
# Requires: pip install pyautogui keyboard mouse pygetwindow
# Run as Admin on Windows so keyboard/mouse hooks work globally.

import threading
import time
import sys

import pyautogui
import keyboard
import mouse
try:
    import pygetwindow as gw
except Exception:
    gw = None  # optional; used only for activating a window

# --- Config ---
DEFAULT_DURATION_SEC = 3.0
ALT_DELAY_SEC = 0.05  # delay between alternating actions (T vs click)
pyautogui.FAILSAFE = True  # move mouse to a corner to abort
pyautogui.PAUSE = 0  # keep it snappy

# --- State ---
target_pos = None                # (x, y) set by right-click
active_window_title = None       # set by F9 (optional)
continuous_mode = False          # toggled by '0'
runner_thread = None
stop_event = threading.Event()
run_lock = threading.Lock()      # prevents overlapping runs


def log(msg):
    print(msg, flush=True)


def set_target_from_right_click(event=None):
    global target_pos
    target_pos = mouse.get_position()
    log(f"[Set] Target click location set to: {target_pos}")


def set_active_window():
    global active_window_title
    if gw is None:
        log("[Warn] pygetwindow not available; skipping active window capture.")
        return
    win = gw.getActiveWindow()
    if win is None:
        log("[Warn] Could not detect active window.")
        return
    active_window_title = win.title
    log(f"[Set] Active window captured: '{active_window_title}'")


def activate_captured_window():
    """Bring the captured window to front if we have it."""
    if gw is None or not active_window_title:
        return
    try:
        matches = [w for w in gw.getAllWindows() if w.title == active_window_title]
        if matches:
            win = matches[0]
            if not win.isActive:
                win.activate()
                time.sleep(0.1)
    except Exception:
        pass


def run_actions(duration_sec: float, continuous: bool):
    """
    Alternates between pressing 't' and left-clicking at target_pos.
    Stops on ESC (stop_event set) or when duration elapses (if not continuous).
    """
    # Bring target app to front if captured
    activate_captured_window()

    start_time = time.time()
    send_t_next = True  # start with 't' as requested

    while not stop_event.is_set():
        if not continuous and (time.time() - start_time) >= duration_sec:
            break

        if send_t_next:
            pyautogui.press('t')
        else:
            # Click at the preset target position without moving the mouse cursor permanently
            pyautogui.click(x=target_pos[0], y=target_pos[1], button='left')

        send_t_next = not send_t_next
        time.sleep(ALT_DELAY_SEC)


def start_runner():
    global runner_thread
    with run_lock:
        if runner_thread and runner_thread.is_alive():
            log("[Info] Already running.")
            return
        if target_pos is None:
            log("[Block] Set a click location first with RIGHT CLICK. Not starting.")
            return

        stop_event.clear()
        dur = float('inf') if continuous_mode else DEFAULT_DURATION_SEC
        mode_txt = "continuous" if continuous_mode else f"{DEFAULT_DURATION_SEC}s"
        log(f"[Start] Alternation starting ({mode_txt}). "
            f"Target={target_pos} | Window='{active_window_title or 'current'}'")
        runner_thread = threading.Thread(target=run_actions, args=(dur, continuous_mode), daemon=True)
        runner_thread.start()


def stop_runner():
    stop_event.set()
    with run_lock:
        if runner_thread and runner_thread.is_alive():
            log("[Stop] Stopping…")
            # small join window to keep hotkeys responsive
            t0 = time.time()
            while runner_thread.is_alive() and time.time() - t0 < 1.0:
                time.sleep(0.05)
        else:
            log("[Info] Not running.")


def toggle_continuous():
    global continuous_mode
    continuous_mode = not continuous_mode
    log(f"[Toggle] Continuous mode is now {'ON' if continuous_mode else 'OFF'}.")


def main():
    log("=== T+Click Alternator ===")
    log("Hotkeys:")
    log("  • Right Click  -> set target click location (REQUIRED before starting)")
    log("  • F9           -> capture active window (optional but recommended)")
    log("  • 0            -> toggle continuous mode ON/OFF")
    log(f"  • Delete       -> START (runs {DEFAULT_DURATION_SEC}s by default unless continuous)")
    log("  • ESC          -> STOP / exit\n")
    log("Tip: Run this as Administrator for global hotkeys to work reliably on Windows.\n")

    # Hook right-click to set target
    mouse.on_right_click(set_target_from_right_click)

    # Keyboard hotkeys
    keyboard.add_hotkey('f9', set_active_window)
    keyboard.add_hotkey('0', toggle_continuous)
    keyboard.add_hotkey('delete', start_runner)
    keyboard.add_hotkey('esc', lambda: (stop_runner(), sys.exit(0)))

    # Keep process alive
    try:
        while True:
            time.sleep(0.10)
    except KeyboardInterrupt:
        stop_runner()
        log("Exiting…")


if __name__ == "__main__":
    main()
