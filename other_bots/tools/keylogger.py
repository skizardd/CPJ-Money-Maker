"""
record_clicks_in_window_f9.py
Windows-only click recorder that logs clicks only while a chosen target window is foreground.

Controls:
  F9    -> Set current foreground window as the target (you must press F9 while the window you want is focused)
  Ctrl+C -> Stop program and save CSV (if events were recorded)

Requires:
  pip install pynput pywin32
"""

import time
import csv
import os
import threading
from pynput import mouse, keyboard
from pynput.keyboard import Key
import win32gui

SAVE_DIR = os.getcwd()
lock = threading.Lock()

# Mutable shared state
TARGET_HWND = None
TARGET_TITLE = "<none>"
events = []
start_time = None
last_time = None
index = 0

# --- Win32 helper funcs ---
def get_foreground_hwnd():
    try:
        return win32gui.GetForegroundWindow()
    except Exception:
        return None

def get_window_title(hwnd):
    try:
        return win32gui.GetWindowText(hwnd)
    except Exception:
        return ""

def screen_to_client(hwnd, x, y):
    try:
        pt = win32gui.ScreenToClient(hwnd, (int(x), int(y)))
        return pt  # (cx, cy)
    except Exception:
        return (None, None)

def write_csv(path, start_ts, total_duration, events_list, target_title):
    header = [
        "index", "type", "button", "screen_x", "screen_y",
        "client_x", "client_y", "timestamp", "delta_since_prev_seconds"
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["# Click recording (window-limited)"])
        w.writerow(["# Target window", target_title])
        w.writerow(["# Start timestamp", f"{start_ts:.6f}"])
        w.writerow(["# Total duration seconds", f"{total_duration:.6f}"])
        w.writerow([])
        w.writerow(header)
        for ev in events_list:
            w.writerow([
                ev["index"], ev["type"], ev["button"],
                ev["screen_x"], ev["screen_y"],
                ev["client_x"], ev["client_y"],
                f"{ev['timestamp']:.6f}",
                f"{ev['delta']:.6f}"
            ])

# --- Mouse callback ---
def on_click(x, y, button, pressed):
    global start_time, last_time, index
    with lock:
        if TARGET_HWND is None:
            return
        fg = get_foreground_hwnd()
        if fg != TARGET_HWND:
            return
        ts = time.time()
        if start_time is None:
            start_time = ts
            last_time = ts
        delta = ts - last_time if last_time is not None else 0.0
        client_x, client_y = screen_to_client(TARGET_HWND, x, y)
        events.append({
            "index": index,
            "type": "press" if pressed else "release",
            "button": str(button),
            "screen_x": int(x),
            "screen_y": int(y),
            "client_x": client_x,
            "client_y": client_y,
            "timestamp": ts,
            "delta": delta
        })
        index += 1
        last_time = ts
        # quick console echo:
        print(f"[{index}] {('P' if pressed else 'R')} {button} screen=({x},{y}) client=({client_x},{client_y}) dt={delta:.3f}s")

# --- Keyboard callback (for F9 target set) ---
def on_key_press(key):
    global TARGET_HWND, TARGET_TITLE
    try:
        if key == Key.f9:
            hwnd = get_foreground_hwnd()
            if hwnd:
                with lock:
                    TARGET_HWND = hwnd
                    TARGET_TITLE = get_window_title(hwnd) or "<unknown>"
                print(f"[control] Target SET -> hwnd={TARGET_HWND} title='{TARGET_TITLE}'")
            else:
                print("[control] Couldn't get foreground window. Try again.")
    except Exception as e:
        print("Keyboard handler error:", e)

# --- Main ---
def main():
    print("=== Click recorder (Windows) ===")
    print("Instructions:")
    print("  1) Focus the window you want to record.")
    print("  2) Press F9 (while that window is focused) to set it as the target.")
    print("  3) Click inside that target window; clicks will be recorded only while it stays frontmost.")
    print("  4) Press Ctrl+C in this console to stop and save CSV.")
    print("Note: This records only mouse clicks (press & release) and their client coords.")
    print()

    ms_listener = mouse.Listener(on_click=on_click)
    kb_listener = keyboard.Listener(on_press=on_key_press)

    ms_listener.start()
    kb_listener.start()

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[main] Stopping listeners...")
        ms_listener.stop()
        kb_listener.stop()
        # Save if we have any events
        with lock:
            if not events:
                print("[main] No events recorded. Exiting without saving.")
                return
            stop_ts = time.time()
            total_dur = stop_ts - (start_time or stop_ts)
            filename = f"click_record_{int(start_time)}.csv" if start_time else "click_record.csv"
            path = os.path.join(SAVE_DIR, filename)
            write_csv(path, start_time or stop_ts, total_dur, events, TARGET_TITLE)
            print(f"[main] Saved {len(events)} events to {path} (duration {total_dur:.3f}s)")

if __name__ == "__main__":
    main()
