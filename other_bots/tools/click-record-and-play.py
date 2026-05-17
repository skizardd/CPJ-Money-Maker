# macro_recorder_player_fullscreen_safe.py
# Quinn • 2-in-1 macro recorder/player with calibration + fullscreen-safe focusing.

import json
import os
import sys
import time
import threading
import ctypes
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple

import keyboard
import mouse
import pyautogui

# Optional helpers (Windows)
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

try:
    import win32api
except Exception:
    win32api = None

# ================= DPI AWARENESS (Windows) =================
if sys.platform.startswith("win"):
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)  # Per-monitor v2
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

# =================== CONFIG / STATE =======================
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

DEFAULT_FILE = "clicks_default.json"
TIME_SCALE = 1.0  # playback speed multiplier

MODE_RECORD = "record"
MODE_PLAY = "play"
mode = MODE_RECORD

runner_thread: Optional[threading.Thread] = None
stop_event = threading.Event()
run_lock = threading.Lock()

# Focus policy
focus_policy = "activate_only"  # "none" | "activate_only" | "restore_then_activate"

# Active window (for client<->screen mapping)
active_hwnd: Optional[int] = None
active_window_title: Optional[str] = None

# Calibration
calibrated = False
calib_offset: Optional[Tuple[int, int]] = None   # screen coords of client origin (0,0)
manual_calib_armed = False

# In-memory events/meta
current_events: List[dict] = []
current_meta = {
    "window_title": None,
    "recorded_at": None,
    "coordinate_basis": "client",
    "focus_policy": focus_policy,
}

# =================== DATA MODEL ===========================
@dataclass
class ClickEvent:
    t: float           # dt since previous event (seconds)
    action: str        # "down" | "up"
    button: str        # "left" | "right" | "middle"
    cx: Optional[int]  # client coords (preferred)
    cy: Optional[int]
    sx: Optional[int]  # screen coords (fallback)
    sy: Optional[int]

# =================== UTILITIES ============================
def log(msg: str):
    print(msg, flush=True)

def get_foreground_hwnd() -> Optional[int]:
    if sys.platform.startswith("win") and win32gui is not None:
        try:
            return win32gui.GetForegroundWindow()
        except Exception:
            return None
    return None

def hwnd_title(hwnd) -> Optional[str]:
    if sys.platform.startswith("win") and win32gui is not None and hwnd:
        try:
            return win32gui.GetWindowText(hwnd)
        except Exception:
            return None
    return None

def set_active_window():
    """F9: lock current active window for client mapping and focusing."""
    global active_hwnd, active_window_title
    hwnd = get_foreground_hwnd()
    if hwnd:
        active_hwnd = hwnd
        active_window_title = hwnd_title(hwnd)
        log(f"[F9] Active window locked: '{active_window_title or 'unknown'}' (hwnd={hwnd})")
        return
    if gw:
        w = gw.getActiveWindow()
        if w:
            active_hwnd = getattr(w, "_hWnd", None)
            active_window_title = w.title
            log(f"[F9] Active window locked via pygetwindow: '{active_window_title}' (hwnd={active_hwnd})")
            return
    log("[F9] Could not detect active window.")

def _is_fullscreen(hwnd) -> bool:
    if not (sys.platform.startswith("win") and win32gui is not None and win32api is not None):
        return False
    try:
        wx0, wy0, wx1, wy1 = win32gui.GetWindowRect(hwnd)
        hmon = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        mi = win32api.GetMonitorInfo(hmon)
        mx0, my0, mx1, my1 = mi["Monitor"]
        # Allow 1px tolerance
        return (abs(wx0 - mx0) <= 1 and abs(wy0 - my0) <= 1 and
                abs(wx1 - mx1) <= 1 and abs(wy1 - my1) <= 1)
    except Exception:
        return False

def cycle_focus_policy():
    """F10: none → activate_only → restore_then_activate"""
    global focus_policy, current_meta
    order = ["none", "activate_only", "restore_then_activate"]
    focus_policy = order[(order.index(focus_policy) + 1) % len(order)]
    current_meta["focus_policy"] = focus_policy
    log(f"[Focus] Policy: {focus_policy}")

def focus_active_window():
    """Bring the saved window to foreground according to focus policy, avoiding fullscreen pop-outs."""
    if not active_hwnd and not active_window_title:
        return
    if focus_policy == "none":
        log("[Focus] Policy 'none' (skipping focus).")
        return

    if sys.platform.startswith("win"):
        if active_hwnd and win32gui is not None:
            try:
                is_fs = _is_fullscreen(active_hwnd)
                if focus_policy == "restore_then_activate" and not is_fs:
                    win32gui.ShowWindow(active_hwnd, win32con.SW_RESTORE)
                # Activate (safe for fullscreen)
                win32gui.SetForegroundWindow(active_hwnd)
                time.sleep(0.05)
                log(f"[Focus] Activated via hwnd (fullscreen={is_fs}, policy={focus_policy}).")
                return
            except Exception as e:
                log(f"[Focus] hwnd focus failed: {e}")
        # Fallback: by title (no restore)
        if gw and active_window_title:
            try:
                wins = [w for w in gw.getAllWindows() if active_window_title in (w.title or "")]
                if wins:
                    wins[0].activate()
                    time.sleep(0.05)
                    log(f"[Focus] Activated by title (policy={focus_policy}).")
            except Exception as e:
                log(f"[Focus] title focus failed: {e}")

# =================== CALIBRATION =========================
def auto_calibrate():
    """F6: determine client(0,0) in screen coords via Win32."""
    global calibrated, calib_offset
    if not (sys.platform.startswith("win") and win32gui is not None and active_hwnd):
        log("[Calib] Auto-calibrate unavailable (Windows+active window required). Try F7 manual.")
        return
    try:
        x0, y0 = win32gui.ClientToScreen(active_hwnd, (0, 0))
        calib_offset = (int(x0), int(y0))
        calibrated = True
        log(f"[Calib] Auto-calibrated. Client(0,0) => screen {calib_offset}")
    except Exception as e:
        log(f"[Calib] Auto-calibrate failed: {e}")

def arm_manual_calibrate():
    """F7: next left click marks client origin (screen coords)."""
    global manual_calib_armed
    manual_calib_armed = True
    log("[Calib] Manual calibration armed. Click once at the TOP-LEFT of the app's content area.")

def clear_calibration():
    """F8: reset calibration."""
    global calibrated, calib_offset, manual_calib_armed
    calibrated = False
    calib_offset = None
    manual_calib_armed = False
    log("[Calib] Cleared.")

def _manual_calib_hook(e):
    """Capture one left-click for manual calibration."""
    global manual_calib_armed, calibrated, calib_offset
    if not manual_calib_armed:
        return
    if isinstance(e, mouse.ButtonEvent) and e.event_type == mouse.DOWN and getattr(e, "button", "left") == "left":
        sx, sy = mouse.get_position()
        calib_offset = (int(sx), int(sy))
        calibrated = True
        manual_calib_armed = False
        log(f"[Calib] Manual calibration set. Client(0,0) => screen {calib_offset}")
        try:
            mouse.unhook(_manual_calib_hook)
        except Exception:
            pass

def client_to_screen(cx: int, cy: int) -> Tuple[int, int]:
    """Client→Screen. Priority: Win32 -> Calibration -> pygetwindow approx -> identity."""
    if sys.platform.startswith("win") and active_hwnd and win32gui is not None:
        try:
            x, y = win32gui.ClientToScreen(active_hwnd, (int(cx), int(cy)))
            return int(x), int(y)
        except Exception:
            pass
    if calibrated and calib_offset:
        return calib_offset[0] + int(cx), calib_offset[1] + int(cy)
    if gw and active_window_title:
        try:
            wins = [w for w in gw.getAllWindows() if active_window_title in (w.title or "")]
            if wins:
                w = wins[0]
                return int(w.left + cx), int(w.top + cy)
        except Exception:
            pass
    return int(cx), int(cy)

def screen_to_client(sx: int, sy: int) -> Tuple[Optional[int], Optional[int]]:
    """Screen→Client. Priority: Win32 -> Calibration -> None."""
    if sys.platform.startswith("win") and active_hwnd and win32gui is not None:
        try:
            cx, cy = win32gui.ScreenToClient(active_hwnd, (int(sx), int(sy)))
            return int(cx), int(cy)
        except Exception:
            pass
    if calibrated and calib_offset:
        return int(sx) - calib_offset[0], int(sy) - calib_offset[1]
    return None, None

# =================== SAVE / LOAD =========================
def save_default(events: List[ClickEvent], meta: dict, path: str = DEFAULT_FILE):
    data = {
        "meta": meta,
        "calibration": {"enabled": calibrated, "offset": calib_offset},
        "events": [asdict(ev) for ev in events],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    log(f"[Save] Default saved to {os.path.abspath(path)}")

def load_default(path: str = DEFAULT_FILE) -> Tuple[List[ClickEvent], dict]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    evs = [
        ClickEvent(
            t=e["t"], action=e["action"], button=e["button"],
            cx=e.get("cx"), cy=e.get("cy"), sx=e.get("sx"), sy=e.get("sy")
        )
        for e in data.get("events", [])
    ]
    meta = data.get("meta", {})
    # Restore calibration
    calib = data.get("calibration", {})
    global calibrated, calib_offset, focus_policy
    calibrated = bool(calib.get("enabled", False))
    off = calib.get("offset")
    calib_offset = tuple(off) if (calibrated and isinstance(off, list) and len(off) == 2) else None
    # Restore focus policy if present
    fp = meta.get("focus_policy")
    if fp in ("none", "activate_only", "restore_then_activate"):
        focus_policy = fp
        log(f"[Focus] Restored policy: {focus_policy}")
    if calibrated and calib_offset:
        log(f"[Load] Restored calibration: Client(0,0) => screen {calib_offset}")
    log(f"[Load] Loaded {len(evs)} events from {os.path.abspath(path)}")
    return evs, meta

# =================== RECORDING ===========================
recording = False
record_events: List[ClickEvent] = []
_last_time = None

def _mouse_event_to_button(evt) -> str:
    try:
        return getattr(evt, "button", "left") or "left"
    except Exception:
        return "left"

def _record_hook(e):
    """Mouse hook during recording."""
    global _last_time, record_events
    if not recording:
        return
    now = time.perf_counter()
    dt = 0.0 if _last_time is None else (now - _last_time)
    _last_time = now

    typ = None
    if isinstance(e, mouse.ButtonEvent):
        if e.event_type == mouse.DOWN:
            typ = "down"
        elif e.event_type == mouse.UP:
            typ = "up"

    if typ:
        btn = _mouse_event_to_button(e)
        sx, sy = mouse.get_position()
        cx, cy = screen_to_client(sx, sy)
        event = ClickEvent(
            t=dt,
            action=typ,
            button=btn,
            cx=cx if cx is not None else None,
            cy=cy if cy is not None else None,
            sx=sx if cx is None else None,
            sy=sy if cy is None else None,
        )
        record_events.append(event)

def start_recording():
    """Delete (in record mode)."""
    global recording, record_events, _last_time, current_meta
    if recording:
        log("[Record] Already recording.")
        return
    record_events = []
    _last_time = None
    recording = True
    current_meta = {
        "window_title": active_window_title,
        "recorded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "coordinate_basis": "client" if (active_hwnd or calibrated) else "screen",
        "focus_policy": focus_policy,
    }
    # Arm manual calibration listener if needed
    if manual_calib_armed:
        try:
            mouse.unhook(_manual_calib_hook)
        except Exception:
            pass
        mouse.hook(_manual_calib_hook)
    mouse.hook(_record_hook)
    log("[Record] Started. Press Esc to stop.")

def stop_recording():
    """Esc (or internal stop)."""
    global recording, current_events
    if not recording:
        return
    try:
        mouse.unhook(_record_hook)
    except Exception:
        pass
    try:
        mouse.unhook(_manual_calib_hook)
    except Exception:
        pass
    recording = False
    current_events = [asdict(ev) for ev in record_events]
    log(f"[Record] Stopped. Captured {len(record_events)} events. (F2 to save default)")

# =================== PLAYBACK ============================
def _play_events(evs: List[ClickEvent], meta: dict):
    if not evs:
        log("[Play] No events to play.")
        return

    focus_active_window()

    log("Starting in 2 seconds… (Esc to stop, move mouse to a corner for failsafe)")
    for i in (2, 1):
        if stop_event.is_set():
            return
        log(f"{i}…")
        time.sleep(1)

    stop_event.clear()

    while not stop_event.is_set():
        for ev in evs:
            if stop_event.is_set():
                break

            # Inter-event wait (responsive)
            wait = max(0.0, ev.t * TIME_SCALE)
            end = time.perf_counter() + wait
            while not stop_event.is_set() and time.perf_counter() < end:
                time.sleep(min(0.02, end - time.perf_counter()))
            if stop_event.is_set():
                break

            # Resolve coordinates
            if ev.cx is not None and ev.cy is not None:
                x, y = client_to_screen(ev.cx, ev.cy)
            elif ev.sx is not None and ev.sy is not None:
                x, y = int(ev.sx), int(ev.sy)
            else:
                continue

            pyautogui.moveTo(x, y)
            if ev.action == "down":
                pyautogui.mouseDown(button=ev.button)
            elif ev.action == "up":
                pyautogui.mouseUp(button=ev.button)

        if not stop_event.is_set():
            time.sleep(0.05)

def start_playback():
    """Delete (in play mode)."""
    global runner_thread
    evs: List[ClickEvent] = []
    meta = {}

    if current_events:
        evs = [ClickEvent(**e) for e in current_events]
        meta = current_meta
        log(f"[Play] Using {len(evs)} in-memory events.")
    else:
        if os.path.exists(DEFAULT_FILE):
            evs, meta = load_default(DEFAULT_FILE)
        else:
            log("[Play] No in-memory events and no default file. Record first or press F3 to load default.")
            return

    with run_lock:
        if runner_thread and runner_thread.is_alive():
            log("[Play] Already running.")
            return
        stop_event.clear()
        runner_thread = threading.Thread(target=_play_events, args=(evs, meta), daemon=True)
        runner_thread.start()
        log("[Play] Started loop. Press Esc to stop.")

def stop_all():
    stop_event.set()
    if recording:
        stop_recording()
    log("[Stop] Requested.")

# =================== HOTKEYS =============================
def on_delete(_):
    if mode == MODE_RECORD:
        start_recording()
    else:
        start_playback()

def on_esc(_):
    stop_all()

def on_page_up(_):
    global mode
    if mode != MODE_RECORD:
        stop_all()
        mode = MODE_RECORD
        log("[Mode] RECORDING (Delete=start, Esc=stop).")

def on_page_down(_):
    global mode
    if mode != MODE_PLAY:
        stop_all()
        mode = MODE_PLAY
        log("[Mode] PLAYING (F3=load default, Delete=start, Esc=stop).")

def on_save_default(_):
    if not current_events:
        log("[Save] Nothing in memory to save.")
        return
    evs = [ClickEvent(**e) for e in current_events]
    meta = dict(current_meta)
    save_default(evs, meta, DEFAULT_FILE)

def on_load_default(_):
    global current_events, current_meta
    if not os.path.exists(DEFAULT_FILE):
        log(f"[Load] No default file at {os.path.abspath(DEFAULT_FILE)}")
        return
    evs, meta = load_default(DEFAULT_FILE)
    current_events = [asdict(e) for e in evs]
    current_meta = meta
    log("[Load] Loaded into memory.")

def on_auto_calib(_):
    auto_calibrate()

def on_manual_calib(_):
    arm_manual_calibrate()
    try:
        mouse.unhook(_manual_calib_hook)
    except Exception:
        pass
    mouse.hook(_manual_calib_hook)

def on_clear_calib(_):
    clear_calibration()

def on_cycle_focus(_):
    cycle_focus_policy()

# =================== MAIN ================================
def main():
    log("Hotkeys:")
    log("  PageUp   = Recording mode")
    log("  PageDown = Playing mode")
    log("  F9       = Lock active window")
    log("  Delete   = Start (record/play)")
    log("  Esc      = Stop")
    log("  F2       = Save default")
    log("  F3       = Load default")
    log("  F6       = Auto-Calibrate (Windows)")
    log("  F7       = Manual-Calibrate (next click = client origin)")
    log("  F8       = Clear Calibration")
    log("  F10      = Cycle focus policy (none → activate_only → restore_then_activate)")
    log("\nTips:")
    log("  • Hit F9 on the target window before recording or playback.")
    log("  • If fullscreen, use focus policy 'activate_only' or 'none' (F10).")
    log("  • Esc stops everything; move mouse to a corner for PyAutoGUI failsafe.")

    keyboard.on_press_key("page up", on_page_up)
    keyboard.on_press_key("page down", on_page_down)
    keyboard.on_press_key("f9", lambda e: set_active_window())
    keyboard.on_press_key("delete", on_delete)
    keyboard.on_press_key("esc", on_esc)
    keyboard.on_press_key("f2", on_save_default)
    keyboard.on_press_key("f3", on_load_default)
    keyboard.on_press_key("f6", on_auto_calib)
    keyboard.on_press_key("f7", on_manual_calib)
    keyboard.on_press_key("f8", on_clear_calib)
    keyboard.on_press_key("f10", on_cycle_focus)

    log("[Mode] RECORDING active. Press Delete to start recording.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop_all()
        log("Exiting…")

if __name__ == "__main__":
    main()
