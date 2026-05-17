import time
import math
import json
from collections import deque

import numpy as np
from PIL import ImageGrab, Image
import cv2

# input + hotkeys
from pynput import keyboard

# Windows: key events + window rect
import win32api
import win32con
import win32gui

# ---------------- Key Map ----------------
VK_CODE = {
    'left_arrow': 0x25,
    'up_arrow': 0x26,
    'right_arrow': 0x27,
    'down_arrow': 0x28,
}

LANE_NAMES = ["left", "up", "down", "right"]
LANE_KEYS  = ["left_arrow", "up_arrow", "down_arrow", "right_arrow"]

# -------------- Config State -------------
class Config:
    # ROI is a screen rect (global coordinates)
    roi_x = 10
    roi_y = 450
    roi_w = 600
    roi_h = 300

    # lane points RELATIVE to ROI (x,y)
    lanes = {
        "left":  None,
        "up":    None,
        "down":  None,
        "right": None,
    }

    # HSV reference + tolerance per lane (set defaults close to your colors; we’ll detect by sampling)
    # If you know the hues, you can set them. Otherwise we’ll sample and compare with a tolerance.
    # Values here are not used as exact targets; sampling at runtime rules.
    tol_h = 15   # hue tolerance
    tol_s = 60   # saturation tolerance
    tol_v = 60   # value tolerance
    sample_radius = 2  # 5x5 neighborhood (2 on each side + center)
    active = False

cfg = Config()

# -------------- Helpers ------------------
def now():
    return time.perf_counter()

def grab_roi():
    """Grabs the ROI from screen, returns PIL image."""
    bbox = (cfg.roi_x, cfg.roi_y, cfg.roi_x + cfg.roi_w, cfg.roi_y + cfg.roi_h)
    return ImageGrab.grab(bbox=bbox)

def to_hsv(np_img_bgr):
    """Convert BGR (cv2) to HSV."""
    return cv2.cvtColor(np_img_bgr, cv2.COLOR_BGR2HSV)

def get_mouse_pos():
    x, y = win32api.GetCursorPos()
    return x, y

def press_keys(keys):
    for k in keys:
        code = VK_CODE[k]
        win32api.keybd_event(code, 0, 0, 0)
        win32api.keybd_event(code, 0, win32con.KEYEVENTF_KEYUP, 0)

def window_rect_of_foreground():
    hwnd = win32gui.GetForegroundWindow()
    rect = win32gui.GetWindowRect(hwnd)  # (left, top, right, bottom)
    # Some windows include borders; that’s fine—we’ll capture the whole thing.
    x, y, r, b = rect
    return x, y, r - x, b - y

def set_roi_to_foreground_window():
    x, y, w, h = window_rect_of_foreground()
    # Optional: shrink slightly to ignore window borders/titlebar if needed
    cfg.roi_x, cfg.roi_y, cfg.roi_w, cfg.roi_h = x, y, w, h
    print(f"[CAL] ROI set to foreground window: x={x}, y={y}, w={w}, h={h}")

def set_lane_from_cursor(lane_name):
    mx, my = get_mouse_pos()
    # convert global mouse pos -> ROI-relative
    rx = mx - cfg.roi_x
    ry = my - cfg.roi_y
    if 0 <= rx < cfg.roi_w and 0 <= ry < cfg.roi_h:
        cfg.lanes[lane_name] = (int(rx), int(ry))
        print(f"[CAL] Lane '{lane_name}' set to ROI-relative: {cfg.lanes[lane_name]}")
    else:
        print(f"[WARN] Mouse not over ROI. Current ROI: ({cfg.roi_x},{cfg.roi_y},{cfg.roi_w},{cfg.roi_h})")

def all_lanes_configured():
    return all(cfg.lanes[name] is not None for name in LANE_NAMES)

def sample_hsv(hsv_img, x, y, r=2):
    """Average HSV in a small square around (x,y)."""
    h, w = hsv_img.shape[:2]
    x0 = max(0, x - r); x1 = min(w - 1, x + r)
    y0 = max(0, y - r); y1 = min(h - 1, y + r)
    patch = hsv_img[y0:y1+1, x0:x1+1, :]
    # Average with wrapping-aware hue? Keep it simple: direct mean is usually fine for small patches.
    mean = patch.reshape(-1, 3).mean(axis=0)
    return mean  # (H,S,V) floats

def within_tol(hsv_avg, hsv_ref, tol_h, tol_s, tol_v):
    # hue is circular; but within small tol, direct diff is ok.
    dh = min(abs(hsv_avg[0] - hsv_ref[0]), 180 - abs(hsv_avg[0] - hsv_ref[0]))
    ds = abs(hsv_avg[1] - hsv_ref[1])
    dv = abs(hsv_avg[2] - hsv_ref[2])
    return (dh <= tol_h) and (ds <= tol_s) and (dv <= tol_v)

# -------------- Detection ----------------
# We’ll “learn” reference HSV per lane on the fly:
lane_refs = {name: None for name in LANE_NAMES}
ref_warmup_frames = 10

def detect_lanes(hsv_img):
    """
    Returns a 'results' string like '1010' for [left, up, down, right].
    Strategy:
      - For each lane point, avg HSV over a small patch.
      - First N frames after start: record reference HSV when it looks stable.
      - Then, check if current HSV is within tolerance => arrow present.
    """
    global lane_refs
    present = ["0", "0", "0", "0"]

    for idx, lane_name in enumerate(LANE_NAMES):
        pt = cfg.lanes[lane_name]
        if pt is None:
            continue
        x, y = pt
        hsv_avg = sample_hsv(hsv_img, x, y, cfg.sample_radius)

        # Initialize reference if missing: we assume “no arrow” looks like background.
        if lane_refs[lane_name] is None:
            lane_refs[lane_name] = hsv_avg
            present[idx] = "0"
            continue

        # Heuristic: “arrow present” = deviates enough from the background ref.
        # Flip logic: treat REF as background; if far enough, call it an arrow.
        # (You can invert this if your ref is the arrow color instead.)
        dev_h = abs(hsv_avg[0] - lane_refs[lane_name][0])
        dev_s = abs(hsv_avg[1] - lane_refs[lane_name][1])
        dev_v = abs(hsv_avg[2] - lane_refs[lane_name][2])
        # Tune these to your UI. Bigger S/V dev usually indicates arrow overlay.
        if (dev_h > 10) or (dev_s > 40) or (dev_v > 40):
            present[idx] = "1"

    return ''.join(present)

# -------------- Main Loop ----------------
def run():
    print("[INFO] Controls:")
    print("  F9   = set ROI to current foreground window")
    print("  F1..F4 = set lane points (Left, Up, Down, Right) from mouse position (ROI-relative)")
    print("  Delete = start/stop bot")
    print("  Esc  = exit\n")

    # Hotkeys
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
                    print("[WARN] Set all four lanes first (F1-F4) before starting.")
                    return
                cfg.active = not cfg.active
                state = "ACTIVE" if cfg.active else "PAUSED"
                print(f"[STATE] {state}")
                # Reset refs when (re)starting
                if cfg.active:
                    for k in lane_refs:
                        lane_refs[k] = None
            elif key == keyboard.Key.esc:
                print("[EXIT] Bye.")
                return False
        except Exception as e:
            print(f"[ERR hotkey] {e}")
        return True

    listener = keyboard.Listener(on_press=on_press)
    listener.start()

    prev = "0000"
    fps_hist = deque(maxlen=30)
    last_frame = now()

    while True:
        frame_start = now()
        img = grab_roi()  # PIL
        np_bgr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        hsv = to_hsv(np_bgr)

        if cfg.active and all_lanes_configured():
            results = detect_lanes(hsv)
            to_press = []
            for i in range(4):
                # edge-trigger when a lane becomes "1"
                if results[i] == "1" and prev[i] == "0":
                    to_press.append(LANE_KEYS[i])
            if to_press:
                press_keys(to_press)
            prev = results
        else:
            prev = "0000"

        # FPS
        frame_end = now()
        dt = frame_end - last_frame
        last_frame = frame_end
        if dt > 0:
            fps_hist.append(1.0 / dt)
        if len(fps_hist) == fps_hist.maxlen:
            print(f"FPS: {sum(fps_hist)/len(fps_hist):.1f} | Active={cfg.active} | ROI=({cfg.roi_x},{cfg.roi_y},{cfg.roi_w},{cfg.roi_h})", end="\r")

        # Small sleep to avoid 100% CPU; tune as needed
        time.sleep(0.001)

if __name__ == "__main__":
    run()
