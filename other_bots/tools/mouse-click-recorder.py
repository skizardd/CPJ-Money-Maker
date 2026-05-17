# click_recorder_qhd_fullscreen.py
# Records left-click positions and timing on main monitor (assumes 2560x1440 fullscreen browser).
# Delete = start/stop recording | F2 = save JSON/CSV | Esc = quit

import json
import csv
import os
import sys
import time
import threading
from datetime import datetime

import keyboard
import mouse

# ---- Optional: improve coordinate accuracy on Windows (DPI awareness) ----
if sys.platform.startswith("win"):
    try:
        import ctypes
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)  # Per-monitor v2
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

# ---------------------- Config ----------------------
MIN_HOLD_SECONDS = 0.10          # only record hold if longer than this
ASSUMED_RESOLUTION = (2560, 1440) # for sanity logging only (no scaling done)
DEFAULT_JSON = "clicks.json"
DEFAULT_CSV  = "clicks.csv"

# ---------------------- State -----------------------
recording = False
start_t = None                  # perf_counter() when recording starts
events = []                     # list[dict]
press_ts = None                 # last left-button DOWN time (perf_counter)
press_pos = None                # (x, y) at left-button DOWN
lock = threading.Lock()

def log(msg: str):
    print(msg, flush=True)

def now_rel() -> float:
    """Seconds since recording started."""
    if start_t is None:
        return 0.0
    return time.perf_counter() - start_t

def on_mouse(e: mouse.ButtonEvent):
    """Capture left-button DOWN/UP with positions and durations."""
    global press_ts, press_pos
    if not recording:
        return
    if not isinstance(e, mouse.ButtonEvent):
        return
    if getattr(e, "button", "left") != "left":
        return  # record left button only

    if e.event_type == mouse.DOWN:
        press_ts = time.perf_counter()
        press_pos = mouse.get_position()
        # We store a 'press' marker only in memory; final event is committed on UP
    elif e.event_type == mouse.UP and press_ts is not None:
        release_ts = time.perf_counter()
        x, y = mouse.get_position()
        # Use press position as the event location (more stable)
        px, py = press_pos if press_pos else (x, y)
        dur = release_ts - press_ts
        data = {
            "t": round(press_ts - start_t, 6),   # when the click started (relative seconds)
            "x": int(px),
            "y": int(py),
            "type": "click" if dur <= MIN_HOLD_SECONDS else "hold",
        }
        if dur > MIN_HOLD_SECONDS:
            data["hold_seconds"] = round(dur, 6)

        with lock:
            events.append(data)

        # reset press trackers
        press_ts = None
        press_pos = None

def start_recording():
    global recording, start_t, events, press_ts, press_pos
    if recording:
        log("[Recorder] Already recording.")
        return
    events = []
    press_ts = None
    press_pos = None
    start_t = time.perf_counter()
    recording = True
    mouse.hook(on_mouse)
    log(f"[Recorder] START @ t=0.000s | Target: fullscreen {ASSUMED_RESOLUTION[0]}x{ASSUMED_RESOLUTION[1]} | Left-clicks only.")
    log("           (Hold > 0.10s will include 'hold_seconds')")

def stop_recording():
    global recording, press_ts, press_pos
    if not recording:
        return
    try:
        mouse.unhook(on_mouse)
    except Exception:
        pass
    recording = False

    # If user stopped while holding the button, finalize a hold up to stop time
    if press_ts is not None:
        dur = time.perf_counter() - press_ts
        px, py = press_pos if press_pos else mouse.get_position()
        data = {
            "t": round(press_ts - start_t, 6),
            "x": int(px),
            "y": int(py),
            "type": "click" if dur <= MIN_HOLD_SECONDS else "hold",
        }
        if dur > MIN_HOLD_SECONDS:
            data["hold_seconds"] = round(dur, 6)
        with lock:
            events.append(data)
        press_ts = None
        press_pos = None

    log(f"[Recorder] STOP | captured {len(events)} event(s).")

def save_files(json_path=DEFAULT_JSON, csv_path=DEFAULT_CSV):
    """Save to JSON and CSV."""
    # JSON
    payload = {
        "meta": {
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
            "resolution_hint": f"{ASSUMED_RESOLUTION[0]}x{ASSUMED_RESOLUTION[1]}",
            "unit": "seconds",
            "min_hold_threshold": MIN_HOLD_SECONDS,
        },
        "events": events,
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    # CSV
    fieldnames = ["t", "x", "y", "type", "hold_seconds"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for ev in events:
            row = {k: ev.get(k) for k in fieldnames}
            w.writerow(row)

    log(f"[Save] Wrote {len(events)} event(s):")
    log(f"       • JSON: {os.path.abspath(json_path)}")
    log(f"       • CSV : {os.path.abspath(csv_path)}")

# ---------------------- Hotkeys ----------------------
def on_delete(_e):
    if recording:
        stop_recording()
    else:
        start_recording()

def on_f2(_e):
    save_files()

def on_esc(_e):
    if recording:
        stop_recording()
    log("[Exit] Bye.")
    os._exit(0)

def main():
    log("Click Recorder (QHD fullscreen, left-button only)")
    log("Hotkeys: Delete = start/stop | F2 = save JSON/CSV | Esc = exit")
    keyboard.on_press_key("delete", on_delete)
    keyboard.on_press_key("f2", on_f2)
    keyboard.on_press_key("esc", on_esc)

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        if recording:
            stop_recording()
        log("[Exit] KeyboardInterrupt.")
        sys.exit(0)

if __name__ == "__main__":
    main()
