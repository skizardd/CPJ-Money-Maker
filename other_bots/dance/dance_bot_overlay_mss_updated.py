# Windows + Python 3.12 x64
# Deps: pip install --only-binary=:all: numpy opencv-python mss pillow pynput pywin32

import time
from collections import deque
import ctypes

import numpy as np
import cv2
import mss

from pynput import keyboard
import win32api, win32con, win32gui

# ---------------- Key Map ----------------
VK = {"LEFT":0x25, "UP":0x26, "RIGHT":0x27, "DOWN":0x28}
LANE_NAMES = ["left","up","down","right"]
LANE_VK    = [VK["LEFT"], VK["UP"], VK["DOWN"], VK["RIGHT"]]

# ---------------- SendInput (with EXTENDED) ----------------
ULONG  = ctypes.c_ulong
DWORD  = ctypes.c_uint32
WORD   = ctypes.c_ushort

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", WORD), ("wScan", WORD), ("dwFlags", DWORD),
                ("time", DWORD), ("dwExtraInfo", ctypes.POINTER(ULONG))]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", DWORD),
                ("dwFlags", DWORD), ("time", DWORD), ("dwExtraInfo", ctypes.POINTER(ULONG))]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", DWORD), ("wParamL", WORD), ("wParamH", WORD)]

class INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", DWORD), ("union", INPUT_UNION)]

user32 = ctypes.windll.user32
MAPVK_VK_TO_VSC     = 0
INPUT_KEYBOARD      = 1
INPUT_MOUSE         = 0
KEYEVENTF_SCANCODE  = 0x0008
KEYEVENTF_KEYUP     = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001

def _send_key(vk: int, is_down: bool):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_SCANCODE | KEYEVENTF_EXTENDEDKEY  # <-- extended for arrows
    if not is_down:
        flags |= KEYEVENTF_KEYUP
    ki = KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
    inp = INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=ki))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

def tap_keys(vks):
    # focus safety: make sure target window is foreground before sending
    focus_target_window()
    for vk in vks: _send_key(vk, True)
    for vk in vks: _send_key(vk, False)

# Optional: minimal mouse click (to focus canvas once)
def click_center_of_roi():
    x = cfg.roi_x + cfg.roi_w // 2
    y = cfg.roi_y + cfg.roi_h // 2
    win32api.SetCursorPos((x, y))
    time.sleep(0.01)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,   0, 0, 0, 0)

# ---------------- Config ----------------
class Config:
    roi_x=10; roi_y=450; roi_w=600; roi_h=300
    lanes = {"left":None,"up":None,"down":None,"right":None}
    tol_h=10; tol_s=40; tol_v=40
    sample_radius=2
    active=False
    show_overlay=True
    hwnd_target=None
    focus_click_on_start=True  # set False if you don't want the auto focus click

cfg = Config()

_sct = mss.mss()
def now(): return time.perf_counter()

# ---------------- ROI helpers ----------------
def _desktop_bounds():
    left   = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
    top    = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
    width  = win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
    height = win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)
    return left, top, width, height

def _clamp_roi(x,y,w,h):
    dx,dy,dw,dh=_desktop_bounds()
    x=max(dx,min(x,dx+dw-1)); y=max(dy,min(y,dy+dh-1))
    w=max(1,min(w,dx+dw-x));  h=max(1,min(h,dy+dh-y))
    return x,y,w,h

def window_rect_of_foreground():
    hwnd = win32gui.GetForegroundWindow()
    x,y,r,b = win32gui.GetWindowRect(hwnd)
    return hwnd,x,y,r-x,b-y

def set_roi_to_foreground_window():
    hwnd,x,y,w,h = window_rect_of_foreground()
    x,y,w,h = _clamp_roi(x,y,w,h)
    cfg.roi_x, cfg.roi_y, cfg.roi_w, cfg.roi_h = x,y,w,h
    cfg.hwnd_target = hwnd
    print(f"[CAL] ROI set to foreground window: x={x}, y={y}, w={w}, h={h}")

def is_target_window_focused():
    return cfg.hwnd_target and win32gui.GetForegroundWindow()==cfg.hwnd_target

def focus_target_window():
    if not cfg.hwnd_target: return
    # Try to bring to front; avoids keys going nowhere
    win32gui.ShowWindow(cfg.hwnd_target, 5)  # SW_SHOW
    win32gui.SetForegroundWindow(cfg.hwnd_target)

# ---------------- Calibration ----------------
def get_mouse_pos(): return win32api.GetCursorPos()

def set_lane_from_cursor(name):
    mx,my = get_mouse_pos()
    rx,ry = mx-cfg.roi_x, my-cfg.roi_y
    if 0<=rx<cfg.roi_w and 0<=ry<cfg.roi_h:
        cfg.lanes[name]=(int(rx),int(ry))
        print(f"[CAL] Lane '{name}' = {cfg.lanes[name]} (ROI-relative)")
    else:
        print(f"[WARN] Mouse not over ROI: ({cfg.roi_x},{cfg.roi_y},{cfg.roi_w},{cfg.roi_h})")

def all_lanes_configured():
    return all(cfg.lanes[n] is not None for n in LANE_NAMES)

# ---------------- Capture ----------------
def grab_roi_bgr():
    x,y,w,h = _clamp_roi(cfg.roi_x,cfg.roi_y,cfg.roi_w,cfg.roi_h)
    mon = {"left":x, "top":y, "width":w, "height":h}
    sct = _sct.grab(mon)
    frame = np.frombuffer(sct.rgb, dtype=np.uint8).reshape(h, w, 3)
    return cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

# ---------------- Detection ----------------
lane_refs = {n:None for n in LANE_NAMES}

def sample_hsv(hsv_img, x, y, r=2):
    H,W = hsv_img.shape[:2]
    x0,x1 = max(0,x-r), min(W-1,x+r)
    y0,y1 = max(0,y-r), min(H-1,y+r)
    patch = hsv_img[y0:y1+1, x0:x1+1, :]
    return patch.reshape(-1,3).mean(axis=0)

def detect_lanes(hsv_img):
    present = ["0","0","0","0"]
    for i,name in enumerate(LANE_NAMES):
        pt = cfg.lanes[name]
        if pt is None: continue
        x,y = pt
        hsv_avg = sample_hsv(hsv_img, x, y, cfg.sample_radius)
        if lane_refs[name] is None:
            lane_refs[name] = hsv_avg
            continue
        dh_raw = abs(hsv_avg[0]-lane_refs[name][0])
        dh = min(dh_raw, 180-dh_raw)
        ds = abs(hsv_avg[1]-lane_refs[name][1])
        dv = abs(hsv_avg[2]-lane_refs[name][2])
        if (dh>cfg.tol_h) or (ds>cfg.tol_s) or (dv>cfg.tol_v):
            present[i]="1"
    return ''.join(present)

# ---------------- Overlay ----------------
COLOR_BG=(40,40,40); COLOR_OK=(80,200,120); COLOR_WARN=(40,170,240)
COLOR_TEXT=(230,230,230); COLOR_POINT=(240,240,40)

def draw_overlay(frame_bgr, results, fps):
    overlay=frame_bgr.copy(); H,W = overlay.shape[:2]
    cv2.rectangle(overlay,(0,0),(W,34),COLOR_BG,-1)
    status = "ACTIVE" if cfg.active else "PAUSED"
    focus  = "FOCUSED" if is_target_window_focused() else "NOT FOCUSED"
    cv2.putText(overlay,f"Dance Contest Bot | {status} | {focus} | FPS {fps:.1f}",
                (10,24),cv2.FONT_HERSHEY_SIMPLEX,0.6,COLOR_TEXT,1,cv2.LINE_AA)
    lamp_y=60; lamp_xs=[60,160,260,360]
    for i,name in enumerate(LANE_NAMES):
        color = COLOR_OK if results[i]=="1" else COLOR_WARN
        cv2.circle(overlay,(lamp_xs[i],lamp_y),16,color,-1)
        cv2.putText(overlay,name.upper(),(lamp_xs[i]-28,lamp_y+36),
                    cv2.FONT_HERSHEY_SIMPLEX,0.45,COLOR_TEXT,1,cv2.LINE_AA)
    for name in LANE_NAMES:
        pt = cfg.lanes[name]
        if pt is None: continue
        x,y = pt
        cv2.drawMarker(overlay,(x,y),COLOR_POINT,markerType=cv2.MARKER_CROSS,
                       markerSize=16,thickness=2)
        cv2.circle(overlay,(x,y),10,COLOR_POINT,1)
    footer = "F9 ROI | F1..F4 lanes | Delete start/stop | O overlay | Esc quit"
    cv2.rectangle(overlay,(0,H-28),(W,H),COLOR_BG,-1)
    cv2.putText(overlay,footer,(10,H-8),cv2.FONT_HERSHEY_SIMPLEX,0.5,COLOR_TEXT,1,cv2.LINE_AA)
    return overlay

# ---------------- Main ----------------
def run():
    print("[INFO] Controls:\n  F9 set ROI to window\n  F1..F4 set lanes (Left,Up,Down,Right)\n  Delete start/stop\n  O overlay toggle\n  Esc exit\n")
    def on_press(key):
        try:
            if key==keyboard.Key.f9: set_roi_to_foreground_window()
            elif key==keyboard.Key.f1: set_lane_from_cursor("left")
            elif key==keyboard.Key.f2: set_lane_from_cursor("up")
            elif key==keyboard.Key.f3: set_lane_from_cursor("down")
            elif key==keyboard.Key.f4: set_lane_from_cursor("right")
            elif key==keyboard.Key.delete:
                if not all_lanes_configured():
                    print("[WARN] Set all four lanes first."); return True
                cfg.active = not cfg.active
                print(f"[STATE] {'ACTIVE' if cfg.active else 'PAUSED'}")
                if cfg.active:
                    # Make sure the game has keyboard focus
                    focus_target_window()
                    if cfg.focus_click_on_start:
                        time.sleep(0.05); click_center_of_roi(); time.sleep(0.05)
                    for k in lane_refs: lane_refs[k]=None
            elif key==keyboard.Key.esc:
                print("[EXIT] Bye."); return False
            else:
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

    prev="0000"; fps_hist=deque(maxlen=30); last=now()
    while True:
        frame_bgr = grab_roi_bgr()
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)

        results="0000"
        if cfg.active and all_lanes_configured():
            results = detect_lanes(hsv)
            if is_target_window_focused():
                rising = [LANE_VK[i] for i in range(4) if results[i]=="1" and prev[i]=="0"]
                if rising: tap_keys(rising)
            prev = results
        else:
            prev = "0000"

        t=now(); dt=t-last; last=t
        if dt>0: fps_hist.append(1.0/dt)
        fps = sum(fps_hist)/len(fps_hist) if fps_hist else 0.0

        if cfg.show_overlay:
            overlay = draw_overlay(frame_bgr, results, fps)
            cv2.imshow("Dance Contest ROI", overlay)
            if cv2.waitKey(1) == ord('q'): break
        else:
            time.sleep(0.001)

    cv2.destroyAllWindows()

if __name__=="__main__":
    run()
