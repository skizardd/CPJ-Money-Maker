# dance_bot_overlay_mss.py
# Requires: Python 3.12 (x64), numpy, opencv-python, mss, pynput, pywin32
# pip install --only-binary=:all: numpy opencv-python mss pynput pywin32

import time
from collections import deque

import numpy as np
import cv2
import mss

from pynput import keyboard
import win32api, win32con, win32gui

# ---------------- Key Map ----------------
VK_CODE = {
    'left_arrow': 0x25,
    'up_arrow': 0x26,
    'right_arrow': 0x27,
    'down_arrow': 0x28,
}
LANE_NAMES = ["left", "up", "down", "right"]
LANE_KEYS  = ["left_arrow", "up_arrow", "down_arrow", "right_arrow"]

# -------------- Config -------------------
class Config:
    # Global screen-space ROI (top-left x,y + width,height)
    roi_x = 10; roi_y = 450; roi_w = 600; roi_h = 300

    # Lane sample points, ROI-relative (x,y)
    lanes = {"left":None, "up":None, "down":None, "right":None}

    # HSV delta tolerances (bigger = more sensitive)
    tol_h = 10
    tol_s = 40
    tol_v = 40

    # sample radius: 2 => 5x5 patch, 3 => 7x7, etc.
    sample_radius = 2

    # runtime flags
    active = False
    show_overlay = True

cfg = Config()

# Detection background refs (HSV), filled when (re)starting
lane_refs = {name: None for name in LANE_NAMES}

# Global MSS grabber (fast)
_sct = mss.mss()

# -------------- Utility ------------------
def now():
    return time.perf_counter()

def desktop_bounds():
    """Virtual desktop bounds (handles multi-monitor layouts)."""
    left   = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
    top    = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
    width  = win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
    height = win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)
    return left, top, width, height

def clamp_roi(x, y, w, h):
    dx, dy, dw, dh = desktop_bounds()
    x = max(dx, min(x, dx + dw - 1))
    y = max(dy, min(y, dy + dh - 1))
    w = max(1, min(w, dx + dw - x))
    h = max(1, min(h, dy + dh - y))
    return x, y, w, h

def window_rect_of_foreground():
    """Return foreground window rect as (x,y,w,h)."""
    hwnd = win32gui.GetForegroundWindow()
    x, y, r, b = win32gui.GetWindowRect(hwnd)
    return x, y, r - x, b - y

def set_roi_to_foreground_window():
    x, y, w, h = window_rect_of_foreground()
    x, y, w, h = clamp_roi(x, y, w, h)
    cfg.roi_x, cfg.roi_y, cfg.roi_w, cfg.roi_h = x, y, w, h
    print(f"[CAL] ROI set to foreground window: x={x}, y={y}, w={w}, h={h}")

def get_mouse_pos():
    return win32api.GetCursorPos()

def set_lane_from_cursor(lane_name):
    mx, my = get_mouse_pos()
    rx, ry = mx - cfg.roi_x, my - cfg.roi_y
    if 0 <= rx < cfg.roi_w and 0 <= ry < cfg.roi_h:
        cfg.lanes[lane_name] = (int(rx), int(ry))
        print(f"[CAL] Lane '{lane_name}' set to {cfg.lanes[lane_name]} (ROI-relative)")
    else:
        print(f"[WARN] Mouse not over ROI. Current ROI: ({cfg.roi_x},{cfg.roi_y},{cfg.roi_w},{cfg.roi_h})")

def all_lanes_configured():
    return all(cfg.lanes[name] is not None for name in LANE_NAMES)

def press_keys(keys):
    for k in keys:
        c = VK_CODE[k]
        win32api.keybd_event(c, 0, 0, 0)
        win32api.keybd_event(c, 0, win32con.KEYEVENTF_KEYUP, 0)

# -------------- Capture ------------------
def grab_roi_bgr():
    """Return a BGR numpy frame of the current ROI using MSS."""
    x, y, w, h = clamp_roi(cfg.roi_x, cfg.roi_y, cfg.roi_w, cfg.roi_h)
    mon = {"left": x, "top": y, "width": w, "height": h}
    sct_img = _sct.grab(mon)
    # sct_img.rgb -> contiguous RGB bytes
    frame = np.frombuffer(sct_img.rgb, dtype=np.uint8).reshape(h, w, 3)
    return cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

# -------------- Detection ----------------
def sample_hsv(hsv_img, x, y, r=2):
    H, W = hsv_img.shape[:2]
    x0, x1 = max(0, x - r), min(W - 1, x + r)
    y0, y1 = max(0, y - r), min(H - 1, y + r)
    patch = hsv_img[y0:y1+1, x0:x1+1, :]
    return patch.reshape(-1, 3).mean(axis=0)  # float mean H,S,V

def detect_lanes(hsv_img):
    """Return '0101' for [L,U,D,R] presence using HSV deltas from background ref."""
    present = ["0", "0", "0", "0"]
    for i, name in enumerate(LANE_NAMES):
        pt = cfg.lanes[name]
        if pt is None:
            continue
        x, y = pt
        hsv_avg = sample_hsv(hsv_img, x, y, cfg.sample_radius)

        # Initialize background reference on first active frames
        if lane_refs[name] is None:
            lane_refs[name] = hsv_avg
            continue

        # Delta with hue wrap-around
        dh_raw = abs(hsv_avg[0] - lane_refs[name][0])
        dh = min(dh_raw, 180 - dh_raw)
        ds = abs(hsv_avg[1] - lane_refs[name][1])
        dv = abs(hsv_avg[2] - lane_refs[name][2])

        if (dh > cfg.tol_h) or (ds > cfg.tol_s) or (dv > cfg.tol_v):
            present[i] = "1"
    return ''.join(present)

# -------------- Overlay ------------------
# BGR colors
COLOR_BG   = (40, 40, 40)
COLOR_TEXT = (230, 230, 230)
COLOR_HIT  = (80, 200, 120)   # lamp on
COLOR_IDLE = (40, 170, 240)   # lamp off
COLOR_POINT= (240, 240, 40)

def draw_overlay(frame_bgr, results, fps):
    overlay = frame_bgr.copy()
    H, W = overlay.shape[:2]

    # Header
    cv2.rectangle(overlay, (0, 0), (W, 34), COLOR_BG, -1)
    status = "ACTIVE" if cfg.active else "PAUSED"
    header = f"Dance Contest Bot  |  {status}  |  FPS {fps:.1f}"
    cv2.putText(overlay, header, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLOR_TEXT, 1, cv2.LINE_AA)

    # Lane lamps
    lamp_y = 60
    lamp_xs = [60, 160, 260, 360]
    for i, name in enumerate(LANE_NAMES):
        color = COLOR_HIT if (len(results) > i and results[i] == "1") else COLOR_IDLE
        cv2.circle(overlay, (lamp_xs[i], lamp_y), 16, color, -1)
        cv2.putText(overlay, name.upper(), (lamp_xs[i] - 28, lamp_y + 36),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, COLOR_TEXT, 1, cv2.LINE_AA)

    # Sample point crosshairs
    for name in LANE_NAMES:
        pt = cfg.lanes[name]
        if pt is None:
            continue
        x, y = pt
        cv2.drawMarker(overlay, (x, y), COLOR_POINT, markerType=cv2.MARKER_CROSS,
                       markerSize=16, thickness=2)
        cv2.circle(overlay, (x, y), 10, COLOR_POINT, 1)

    # Footer controls
    footer = "F9 set ROI | F1..F4 set lanes | Delete start/stop | O overlay | Esc quit"
    cv2.rectangle(overlay, (0, H - 28), (W, H), COLOR_BG, -1)
    cv2.putText(overlay, footer, (10, H - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLOR_TEXT, 1, cv2.LINE_AA)

    return overlay

# -------------- Main ---------------------
def run():
    print("[INFO] Controls:")
    print("  F9 = set ROI to FOREGROUND window")
    print("  F1..F4 = set lanes (Left,Up,Down,Right) at mouse position (ROI-relative)")
    print("  Delete = start/stop | O = toggle overlay | Esc = exit\n")

    def on_press(key):
        try:
            if key == keyboard.Key.f9:
                set_roi_to_foreground_window()
            elif key == keyboard.Key.f1:
                set_lane_from_cursor("left")
            elif key == keyboard.Key.f2:
                set_lane_from_cursor("up")
            elif key == keyboard.Key.f3:
                set_lane_from_cursor("down")
            elif key == keyboard.Key.f4:
                set_lane_from_cursor("right")
            elif key == keyboard.Key.delete:
                if not all_lanes_configured():
                    print("[WARN] Set all four lanes first (F1..F4).")
                    return
                cfg.active = not cfg.active
                state = "ACTIVE" if cfg.active else "PAUSED"
                print(f"[STATE] {state}")
                if cfg.active:
                    for k in lane_refs:
                        lane_refs[k] = None  # reset background refs on (re)start
            elif key == keyboard.Key.esc:
                print("[EXIT] Bye.")
                return False
            else:
                # Toggle overlay with 'o'/'O'
                try:
                    if key.char in ('o', 'O'):
                        cfg.show_overlay = not cfg.show_overlay
                        print(f"[OVERLAY] {'ON' if cfg.show_overlay else 'OFF'}")
                except AttributeError:
                    pass
        except Exception as e:
            print(f"[ERR hotkey] {e}")
        return True

    listener = keyboard.Listener(on_press=on_press)
    listener.start()

    prev = "0000"
    fps_hist = deque(maxlen=30)
    last_t = now()

    while True:
        # Capture
        frame_bgr = grab_roi_bgr()
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)

        # Detect + press
        results = "0000"
        if cfg.active and all_lanes_configured():
            results = detect_lanes(hsv)
            to_press = [LANE_KEYS[i] for i in range(4) if results[i] == "1" and prev[i] == "0"]
            if to_press:
                press_keys(to_press)
            prev = results
        else:
            prev = "0000"

        # FPS
        t = now()
        dt = t - last_t
        last_t = t
        if dt > 0:
            fps_hist.append(1.0 / dt)
        fps = sum(fps_hist) / len(fps_hist) if fps_hist else 0.0

        # Overlay
        if cfg.show_overlay:
            overlay = draw_overlay(frame_bgr, results, fps)
            cv2.imshow("Dance Contest ROI", overlay)
            if cv2.waitKey(1) == ord('q'):  # optional 'q' to close overlay
                break
        else:
            time.sleep(0.001)  # tiny breather if not drawing

    cv2.destroyAllWindows()

if __name__ == "__main__":
    run()
