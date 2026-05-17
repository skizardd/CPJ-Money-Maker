# loop_replay_clicks.py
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
pyautogui.FAILSAFE = True   # Move mouse to any corner to abort
pyautogui.PAUSE = 0         # No implicit delay between PyAutoGUI calls
TIME_SCALE = 1.0            # >1.0 slow down, <1.0 speed up entire timeline

# --- State ---
active_window_title = None
runner_thread = None
stop_event = threading.Event()
run_lock = threading.Lock()  # prevents overlapping runs

# Event format: ("P" or "R", (x, y), dt_sec_since_previous_event)
events = [
    ("P", (695, 499), 0.000),
    ("R", (696, 499), 0.090),
    ("P", (1040, 636), 3.270),
    ("R", (1040, 636), 0.084),
    ("P", (1030, 902), 1.224),
    ("R", (1030, 902), 0.073),
    ("P", (1121, 1038), 1.713),
    ("R", (1125, 1037), 0.775),
    ("P", (1064, 833), 1.973),
    ("R", (1064, 833), 0.120),
    ("P", (640, 426), 1.023),
    ("R", (640, 426), 0.102),
    ("P", (1055, 641), 2.861),
    ("R", (1055, 641), 0.074),
    ("P", (1103, 907), 1.071),
    ("R", (1104, 908), 0.087),
    ("P", (1136, 1007), 0.584),
    ("R", (1141, 1008), 0.718),
    ("P", (987, 836), 1.984),
    ("R", (994, 837), 0.090),
    ("P", (663, 454), 0.709),
    ("R", (663, 454), 0.087),
    ("P", (1062, 657), 2.948),
    ("R", (1062, 657), 0.086),
    ("P", (1090, 896), 0.930),
    ("R", (1090, 896), 0.088),
    ("P", (1160, 1015), 0.618),
    ("R", (1164, 1016), 0.791),
    ("P", (1080, 859), 2.052),
    ("R", (1080, 859), 0.100),
]

def log(msg):
    print(msg, flush=True)

def set_active_window():
    """Bind to F9: capture the title of the currently active window."""
    global active_window_title
    if gw is None:
        log("[F9] pygetwindow not available; cannot capture active window.")
        return
    w = gw.getActiveWindow()
    if w:
        active_window_title = w.title
        log(f"[F9] Active window set: '{active_window_title}'")
    else:
        log("[F9] No active window detected.")

def focus_active_window():
    """If we've saved a window title, bring that window to front."""
    if gw is None or not active_window_title:
        return
    # Find the first window whose title contains the saved title (robust for dynamic titles)
    matches = [w for w in gw.getAllWindows() if active_window_title in (w.title or "")]
    if matches:
        try:
            matches[0].activate()
            time.sleep(0.2)  # small settle time
            log(f"[Focus] Activated '{matches[0].title}'")
        except Exception as e:
            log(f"[Focus] Failed to activate window: {e}")

def run_loop():
    """Continuously replay the event timeline until Esc is pressed."""
    try:
        focus_active_window()
        log("Starting in 2 seconds… (Esc to stop, move mouse to a corner to failsafe)")
        for i in (2, 1):
            log(f"{i}…")
            time.sleep(1)

        stop_event.clear()
        while not stop_event.is_set():
            t_start = time.perf_counter()
            for idx, (action, (x, y), dt) in enumerate(events, start=1):
                if stop_event.is_set():
                    break
                # Respect inter-event timing
                sleep_time = max(0.0, dt * TIME_SCALE)
                if sleep_time:
                    # Sleep in small chunks so Esc can be caught promptly
                    end_time = time.perf_counter() + sleep_time
                    while not stop_event.is_set() and time.perf_counter() < end_time:
                        time.sleep(min(0.02, end_time - time.perf_counter()))
                    if stop_event.is_set():
                        break

                pyautogui.moveTo(x, y)
                if action == "P":
                    pyautogui.mouseDown(button="left")
                elif action == "R":
                    pyautogui.mouseUp(button="left")
                else:
                    log(f"[Warn] Unknown action {action} at event {idx}; skipping.")
                # Optional: print progress
                # log(f"[{idx}] {action} @ ({x},{y})")

            # Small breather between loops
            if not stop_event.is_set():
                time.sleep(0.05)

        elapsed = time.perf_counter() - t_start
        log(f"Stopped. Elapsed this run: {elapsed:.2f}s")
    finally:
        with run_lock:
            # Mark thread end so Delete can start again later
            global runner_thread
            runner_thread = None

def start_run_hotkey():
    """Delete key: start loop if not already running."""
    global runner_thread
    with run_lock:
        if runner_thread and runner_thread.is_alive():
            log("[Delete] Already running; ignoring.")
            return
        stop_event.clear()
        runner_thread = threading.Thread(target=run_loop, daemon=True)
        runner_thread.start()
        log("[Delete] Started loop.")

def stop_run_hotkey():
    """Esc key: signal stop."""
    stop_event.set()
    log("[Esc] Stop requested.")

def main():
    log("Hotkeys: F9 = set active window | Delete = start | Esc = stop")
    keyboard.on_press_key("f9", lambda e: set_active_window())
    keyboard.on_press_key("delete", lambda e: start_run_hotkey())
    keyboard.on_press_key("esc", lambda e: stop_run_hotkey())

    try:
        # Keep the main thread alive to listen for hotkeys
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop_event.set()
        log("Exiting…")

if __name__ == "__main__":
    # On Windows, 'keyboard' may require admin privileges for global hooks.
    if sys.platform.startswith("win") and not keyboard.is_pressed:
        pass
    main()
