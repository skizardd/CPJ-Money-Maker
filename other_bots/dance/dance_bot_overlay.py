import time
from collections import deque

import numpy as np
import mss
from PIL import ImageGrab
import cv2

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
    roi_x = 10; roi_y = 450; roi_w = 600; roi_h = 300
    lanes = {"left":None,"up":None,"down":None,"right":None}
    tol_h = 10; tol_s = 40; tol_v = 40
    sample_radius = 2
    active = False
    show_overlay = True
cfg = Config()

lane_refs = {name: None for name in LANE_NAMES}

# -------------- Utils --------------------
def now(): return time.perf_counter()

def grab_roi():
    bbox = (cfg.roi_x, cfg.roi_y, cfg.roi_x + cfg.roi_w, cfg.roi_y + cfg.roi_h)
    return ImageGrab.grab(bbox=bbox)

def to_hsv(np_img_bgr):
    return cv2.cvtColor(np_img_bgr, cv2.COLOR_BGR2HSV)

def get_mouse_pos():
    return win32api.GetCursorPos()

def press_keys(keys):
    for k in keys:
        c = VK_CODE[k]
        win32api.keybd_event(c, 0, 0, 0)
        win32api.keybd_event(c, 0, win32con.KEYEVENTF_KEYUP, 0)

def window_rect_of_foreground():
    hwnd = win32gui.GetForegroundWindow()
    x, y, r, b = win32gui.GetWindowRect(hwnd)
    return x, y, r-x, b-y

def set_roi_to_foreground_window():
    x, y, w, h = window_rect_of_foreground()
    cfg.roi_x, cfg.roi_y, cfg.roi_w, cfg.roi_h = x, y, w, h
    print(f"[CAL] ROI set to foreground window: x={x}, y={y}, w={w}, h={h}")

def set_lane_from_cursor(lane_name):
    mx, my = get_mouse_pos()
    rx, ry = mx - cfg.roi_x, my - cfg.roi_y
    if 0 <= rx < cfg.roi_w and 0 <= ry < cfg.roi_h:
        cfg.lanes[lane_name] = (int(rx), int(ry))
        print(f"[CAL] Lane '{lane_name}' set to {cfg.lanes[lane_name]} (ROI-relative)")
    else:
        print(f"[WARN] Mouse not over ROI. Current ROI: ({cfg.roi_x},{cfg.roi_y},{cfg.roi_w},{cfg.roi_h})")

def all_lanes_configured():
    return all(cfg.lanes[n] is not None for n in LANE_NAMES)

def sample_hsv(hsv_img, x, y, r=2):
    H, W = hsv_img.shape[:2]
    x0, x1 = max(0,x-r), min(W-1,x+r)
    y0, y1 = max(0,y-r), min(H-1,y+r)
    patch = hsv_img[y0:y1+1, x0:x1+1, :]
    return patch.reshape(-1,3).mean(axis=0)

# -------------- Detection ----------------
def detect_lanes(hsv_img):
    global lane_refs
    present = ["0","0","0","0"]
    for i, name in enumerate(LANE_NAMES):
        pt = cfg.lanes[name]
        if pt is None: continue
        x, y = pt
        hsv_avg = sample_hsv(hsv_img, x, y, cfg.sample_radius)
        # initialize background ref first active frame
        if lane_refs[name] is None:
            lane_refs[name] = hsv_avg
            continue
        dh = min(abs(hsv_avg[0]-lane_refs[name][0]), 180-abs(hsv_avg[0]-lane_refs[name][0]))
        ds = abs(hsv_avg[1]-lane_refs[name][1])
        dv = abs(hsv_avg[2]-lane_refs[name][2])
        if (dh>cfg.tol_h) or (ds>cfg.tol_s) or (dv>cfg.tol_v):
            present[i] = "1"
    return ''.join(present)

# -------------- Overlay ------------------
# Colors in BGR
COLOR_BG = (40,40,40)
COLOR_OK = (80,200,120)     # green
COLOR_WARN = (40,170,240)   # cyan
COLOR_HIT = (60,60,230)     # red
COLOR_TEXT = (230,230,230)
COLOR_POINT = (240,240,40)

def draw_overlay(frame_bgr, results, fps):
    overlay = frame_bgr.copy()
    H, W = overlay.shape[:2]

    # Title bar
    cv2.rectangle(overlay, (0,0), (W, 34), COLOR_BG, -1)
    status = "ACTIVE" if cfg.active else "PAUSED"
    cv2.putText(overlay, f"Dance Contest Bot  |  {status}  |  FPS {fps:.1f}",
                (10,24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLOR_TEXT, 1, cv2.LINE_AA)

    # Lane lamps
    lamp_y = 60
    lamp_xs = [60, 160, 260, 360]
    for i, name in enumerate(LANE_NAMES):
        color = COLOR_OK if results[i]=="1" else COLOR_WARN
        cv2.circle(overlay, (lamp_xs[i], lamp_y), 16, color, -1)
        cv2.putText(overlay, name.upper(), (lamp_xs[i]-28, lamp_y+36),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, COLOR_TEXT, 1, cv2.LINE_AA)

    # Sample points
    for i, name in enumerate(LANE_NAMES):
        pt = cfg.lanes[name]
        if pt is None: continue
        x, y = pt
        cv2.drawMarker(overlay, (x,y), COLOR_POINT, markerType=cv2.MARKER_CROSS,
                       markerSize=16, thickness=2)
        cv2.circle(overlay, (x,y), 10, COLOR_POINT, 1)

    # Controls footer
    footer = "F9 set ROI | F1..F4 set lanes | Delete start/stop | O overlay | Esc quit"
    cv2.rectangle(overlay, (0,H-28), (W,H), COLOR_BG, -1)
    cv2.putText(overlay, footer, (10,H-8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLOR_TEXT, 1, cv2.LINE_AA)

    return overlay

# -------------- Main ---------------------
def run():
    print("[INFO] Controls:")
    print("  F9 = set ROI to foreground window")
    print("  F1..F4 = set lanes (Left,Up,Down,Right) at mouse")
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
                    print("[WARN] Set all four lanes first.")
                    return
                cfg.active = not cfg.active
                state = "ACTIVE" if cfg.active else "PAUSED"
                print(f"[STATE] {state}")
                if cfg.active:
                    for k in lane_refs: lane_refs[k] = None
            elif key == keyboard.Key.esc:
                print("[EXIT] Bye.")
                return False
            else:
                # toggle overlay with 'o'
                try:
                    if key.char in ('o','O'):
                        cfg.show_overlay = not cfg.show_overlay
                        print(f"[OVERLAY] {'ON' if cfg.show_overlay else 'OFF'}")
                except AttributeError:
                    pass
        except Exception as e:
            print(f"[ERR hotkey] {e}")
        return True

    listener = keyboard.Listener(on_press=on_press); listener.start()

    prev = "0000"
    fps_hist = deque(maxlen=30)
    last = now()

    while True:
        frame = np.array(grab_roi())                   # RGB
        frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        hsv = to_hsv(frame_bgr)

        results = "0000"
        if cfg.active and all_lanes_configured():
            results = detect_lanes(hsv)
            to_press = [LANE_KEYS[i] for i in range(4) if results[i]=="1" and prev[i]=="0"]
            if to_press: press_keys(to_press)
            prev = results
        else:
            prev = "0000"

        # FPS
        now_t = now()
        dt = now_t - last; last = now_t
        if dt>0: fps_hist.append(1.0/dt)
        fps = sum(fps_hist)/len(fps_hist) if fps_hist else 0.0

        if cfg.show_overlay:
            overlay = draw_overlay(frame_bgr, results, fps)
            cv2.imshow("Dance Contest ROI", overlay)
            # small wait to keep the window responsive
            if cv2.waitKey(1) == ord('q'):
                break
        else:
            # still keep a tiny sleep to avoid 100% CPU
            time.sleep(0.001)

    cv2.destroyAllWindows()

if __name__ == "__main__":
    run()
