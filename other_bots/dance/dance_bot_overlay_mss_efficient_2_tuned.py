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
MAPVK_VK_TO_VSC       = 0
INPUT_KEYBOARD        = 1
KEYEVENTF_SCANCODE    = 0x0008
KEYEVENTF_KEYUP       = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001

def _send_key(vk: int, is_down: bool):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_SCANCODE | KEYEVENTF_EXTENDEDKEY  # arrows are extended keys
    if not is_down:
        flags |= KEYEVENTF_KEYUP
    ki = KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
    inp = INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=ki))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

def tap_keys(vks):
    focus_target_window()
    for vk in vks: _send_key(vk, True)
    for vk in vks: _send_key(vk, False)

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

    # Global presence thresholds (HSV deltas)
    tol_h=10; tol_s=40; tol_v=40

    # Per-lane overrides (None = use global)
    # UP lane (yellow) often benefits from a larger patch and slightly looser S/V.
    lane_tuning = {
        "left":  {"sample_radius":1, "tol_h":None, "tol_s":None, "tol_v":None, "gate_offset_px":10, "use_gate":True},
        "up":    {"sample_radius":2, "tol_h":None, "tol_s":35,   "tol_v":35,   "gate_offset_px":12, "use_gate":True},
        "down":  {"sample_radius":2, "tol_h":None, "tol_s":35, "tol_v":35, "gate_offset_px":12, "use_gate":True},
        "right": {"sample_radius":1, "tol_h":None, "tol_s":None, "tol_v":None, "gate_offset_px":10, "use_gate":True},
    }

    # Performance
    overlay_every_n = 3             # draw overlay every N frames
    show_overlay=True

    # Debounce / cooldown / latch
    confirm_frames = 2              # require N consecutive "1" frames
    min_press_gap_ms = 60           # per-lane cooldown
    bg_ema = 0.10                   # background EMA when "clear"
    must_clear = True               # require a '0' frame after any tap

    # Anti-premature extras
    slope_guard = True              # confirm only if main score is rising
    slope_eps = 1.0                 # minimal increase to consider "rising"

    # Focus
    active=False
    hwnd_target=None
    focus_click_on_start=True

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
    win32gui.ShowWindow(cfg.hwnd_target, 5)  # SW_SHOW
    win32gui.SetForegroundWindow(cfg.hwnd_target)

def shrink_roi_to_lanes(margin=120):
    pts = [cfg.lanes[n] for n in ("left","up","down","right") if cfg.lanes[n] is not None]
    if len(pts) < 4:
        print("[WARN] Set all four lane points first (F1..F4).")
        return
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    minx = max(0, min(xs) - margin)
    maxx = min(cfg.roi_w - 1, max(xs) + margin)
    miny = max(0, min(ys) - margin)
    maxy = min(cfg.roi_h - 1, max(ys) + margin)
    new_x = cfg.roi_x + minx
    new_y = cfg.roi_y + miny
    new_w = max(1, (maxx - minx + 1))
    new_h = max(1, (maxy - miny + 1))
    cfg.roi_x, cfg.roi_y, cfg.roi_w, cfg.roi_h = new_x, new_y, new_w, new_h
    print(f"[CAL] ROI shrunk to lanes: x={new_x}, y={new_y}, w={new_w}, h={new_h}")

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
    frame = np.frombuffer(sct.rgb, dtype=np.uint8).reshape(h, w, 3)  # RGB
    return cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

# ---------------- Detection helpers ----------------
lane_refs       = {n:None    for n in LANE_NAMES}            # background HSV refs
lane_confirm    = {n:0       for n in LANE_NAMES}            # consecutive "1" frames
lane_last_press = {n:0.0     for n in LANE_NAMES}            # last tap time
lane_need_clear = {n:False   for n in LANE_NAMES}            # must see a '0' after tap
lane_prev_score = {n:0.0     for n in LANE_NAMES}            # last main score for slope
lane_pre_hist   = {n:deque(maxlen=4) for n in LANE_NAMES}    # recent pre-gate booleans

def _lane_param(name, key, default):
    val = cfg.lane_tuning.get(name, {}).get(key)
    return default if val is None else val

def _patch_hsv(bgr_img, x, y, r=1):
    H, W = bgr_img.shape[:2]
    x0, x1 = max(0, x - r), min(W - 1, x + r)
    y0, y1 = max(0, y - r), min(H - 1, y + r)
    patch_bgr = bgr_img[y0:y1+1, x0:x1+1, :]
    patch_hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
    return patch_hsv.reshape(-1, 3).mean(axis=0)

def _delta_score(hsv_avg, hsv_ref, name):
    tol_h = _lane_param(name, "tol_h", cfg.tol_h)
    tol_s = _lane_param(name, "tol_s", cfg.tol_s)
    tol_v = _lane_param(name, "tol_v", cfg.tol_v)

    dh_raw = abs(hsv_avg[0] - hsv_ref[0]); dh = min(dh_raw, 180 - dh_raw)
    ds = abs(hsv_avg[1] - hsv_ref[1])
    dv = abs(hsv_avg[2] - hsv_ref[2])
    present = (dh > tol_h) or (ds > tol_s) or (dv > tol_v)
    score = max(ds, dv, 2.0 * dh)  # scalar strength
    return present, score

def detect_main_and_pre(frame_bgr):
    """
    Returns:
      results_str: '1010' for main points
      scores:      dict lane->main score
      pre_hits:    dict lane->bool for pre-gate point (y - gate_offset_px), guarded against ROI clip
    Adapts background refs slightly when a lane is clear.
    """
    present_bits = ["0","0","0","0"]
    scores = {}
    pre_hits = {}

    H, W = frame_bgr.shape[:2]

    for i, name in enumerate(LANE_NAMES):
        pt = cfg.lanes[name]
        if pt is None:
            scores[name] = 0.0
            pre_hits[name] = False
            continue

        x, y = pt
        r = _lane_param(name, "sample_radius", 1)

        # Seed background
        if lane_refs[name] is None:
            lane_refs[name] = _patch_hsv(frame_bgr, x, y, r)
            scores[name] = 0.0
            pre_hits[name] = False
            continue

        # Main point
        hsv_avg = _patch_hsv(frame_bgr, x, y, r)
        present, score = _delta_score(hsv_avg, lane_refs[name], name)
        scores[name] = float(score)
        if present:
            present_bits[i] = "1"
        else:
            # Adapt background slowly when clear
            lane_refs[name] = (1.0 - cfg.bg_ema) * lane_refs[name] + cfg.bg_ema * hsv_avg

        # Pre-gate (guard against ROI clip)
        gate_ok = _lane_param(name, "use_gate", True)
        if gate_ok:
            off = int(_lane_param(name, "gate_offset_px", 10))
            y_pre = y - off
            if y_pre < 0:  # shrunk ROI might clip pre sample
                pre_hits[name] = True  # don't block due to geometry
            else:
                hsv_pre = _patch_hsv(frame_bgr, x, y_pre, r)
                pre_present, _ = _delta_score(hsv_pre, lane_refs[name], name)
                pre_hits[name] = bool(pre_present)
        else:
            pre_hits[name] = True

    return ''.join(present_bits), scores, pre_hits

# ---------------- Decision (debounce + cooldown + must-clear + gate + slope) ----------------
def decide_taps(results_str, scores, pre_hits):
    taps = []
    t_now = now()

    for i, name in enumerate(LANE_NAMES):
        r = results_str[i]
        score = scores.get(name, 0.0)

        # Must see a clear frame after any tap
        if cfg.must_clear and lane_need_clear[name]:
            if r == "0":
                lane_need_clear[name] = False
                lane_confirm[name] = 0
                lane_prev_score[name] = score
            else:
                lane_prev_score[name] = score
                continue

        # Temporal confirmation counter
        if r == "1":
            lane_confirm[name] += 1
        else:
            lane_confirm[name] = 0

        # Rising-slope guard
        rising_ok = True
        if cfg.slope_guard and r == "1":
            rising_ok = (score >= lane_prev_score[name] + cfg.slope_eps)

        # Pre-gate guard: require a recent pre-hit
        gate_ok = True
        if _lane_param(name, "use_gate", True):
            lane_pre_hist[name].append(1 if pre_hits[name] else 0)
            recent = list(lane_pre_hist[name])[-cfg.confirm_frames:]
            gate_ok = (sum(recent) >= 1)

        # Fire?
        if (lane_confirm[name] >= cfg.confirm_frames) and rising_ok and gate_ok:
            since_ms = (t_now - lane_last_press[name]) * 1000.0
            if since_ms >= cfg.min_press_gap_ms:
                taps.append(LANE_VK[i])
                lane_last_press[name] = t_now
                lane_confirm[name] = 0
                if cfg.must_clear:
                    lane_need_clear[name] = True

        lane_prev_score[name] = score

    return taps

# ---------------- Overlay ----------------
COLOR_BG=(40,40,40); COLOR_OK=(80,200,120); COLOR_WARN=(40,170,240)
COLOR_TEXT=(230,230,230); COLOR_POINT=(240,240,40)

def draw_overlay(frame_bgr, results, fps, scores):
    overlay=frame_bgr.copy(); H,W = overlay.shape[:2]
    cv2.rectangle(overlay,(0,0),(W,34),COLOR_BG,-1)
    status = "ACTIVE" if cfg.active else "PAUSED"
    focus  = "FOCUSED" if is_target_window_focused() else "NOT FOCUSED"
    cv2.putText(overlay,f"Dance Contest Bot | {status} | {focus} | FPS {fps:.1f}",
                (10,24),cv2.FONT_HERSHEY_SIMPLEX,0.6,COLOR_TEXT,1,cv2.LINE_AA)

    # Lane lamps + score readouts
    lamp_y=60; lamp_xs=[60,160,260,360]
    for i,name in enumerate(LANE_NAMES):
        color = COLOR_OK if results[i]=="1" else COLOR_WARN
        cv2.circle(overlay,(lamp_xs[i],lamp_y),16,color,-1)
        cv2.putText(overlay,name.upper(),(lamp_xs[i]-28,lamp_y+34),
                    cv2.FONT_HERSHEY_SIMPLEX,0.45,COLOR_TEXT,1,cv2.LINE_AA)
        s = scores.get(name, 0.0)
        cv2.putText(overlay,f"{s:4.0f}",(lamp_xs[i]-18,lamp_y+52),
                    cv2.FONT_HERSHEY_SIMPLEX,0.45,COLOR_TEXT,1,cv2.LINE_AA)

    # Sample points
    for name in LANE_NAMES:
        pt = cfg.lanes[name]
        if pt is None: continue
        x,y = pt
        cv2.drawMarker(overlay,(x,y),COLOR_POINT,markerType=cv2.MARKER_CROSS,
                       markerSize=16,thickness=2)
        cv2.circle(overlay,(x,y),10,COLOR_POINT,1)
        # draw pre-gate marker if enabled and in-bounds
        if _lane_param(name, "use_gate", True):
            off = int(_lane_param(name, "gate_offset_px", 10))
            y_pre = y - off
            if y_pre >= 0:
                cv2.circle(overlay,(x,y_pre),4,(200,200,80),-1)

    footer = "F9 ROI | F10 shrink | F1..F4 lanes | Delete start/stop | O overlay | Esc quit"
    cv2.rectangle(overlay,(0,H-28),(W,H),COLOR_BG,-1)
    cv2.putText(overlay,footer,(10,H-8),cv2.FONT_HERSHEY_SIMPLEX,0.5,COLOR_TEXT,1,cv2.LINE_AA)
    return overlay

# ---------------- Main ----------------
def run():
    print("[INFO] Controls:")
    print("  F9    = set ROI to foreground window")
    print("  F10   = shrink ROI to lanes (+margin)")
    print("  F1..F4= set lanes (Left, Up, Down, Right) at mouse")
    print("  Delete= start/stop | O = overlay toggle | Esc = exit\n")

    def on_press(key):
        try:
            if key==keyboard.Key.f9:
                set_roi_to_foreground_window()
            elif key==keyboard.Key.f10:
                shrink_roi_to_lanes(margin=120)
            elif key==keyboard.Key.f1:
                set_lane_from_cursor("left")
            elif key==keyboard.Key.f2:
                set_lane_from_cursor("up")
            elif key==keyboard.Key.f3:
                set_lane_from_cursor("down")
            elif key==keyboard.Key.f4:
                set_lane_from_cursor("right")
            elif key==keyboard.Key.delete:
                if not all_lanes_configured():
                    print("[WARN] Set all four lanes first."); return True
                cfg.active = not cfg.active
                print(f"[STATE] {'ACTIVE' if cfg.active else 'PAUSED'}")
                if cfg.active:
                    focus_target_window()
                    if cfg.focus_click_on_start:
                        time.sleep(0.05); click_center_of_roi(); time.sleep(0.05)
                    # reset adaptive state
                    for k in lane_refs:       lane_refs[k]=None
                    for k in lane_confirm:    lane_confirm[k]=0
                    for k in lane_last_press: lane_last_press[k]=0.0
                    for k in lane_need_clear: lane_need_clear[k]=False
                    for k in lane_prev_score: lane_prev_score[k]=0.0
                    for k in lane_pre_hist:   lane_pre_hist[k].clear()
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

    fps_hist=deque(maxlen=30)
    prev_time = now()
    frame_count = 0
    results = "0000"
    scores = {name:0.0 for name in LANE_NAMES}
    pre_hits = {name:False for name in LANE_NAMES}

    while True:
        frame_count += 1
        frame_bgr = grab_roi_bgr()

        if cfg.active and all_lanes_configured():
            results, scores, pre_hits = detect_main_and_pre(frame_bgr)
            if is_target_window_focused():
                to_press = decide_taps(results, scores, pre_hits)
                if to_press:
                    tap_keys(to_press)
        else:
            results = "0000"

        # FPS
        t = now(); dt = t - prev_time; prev_time = t
        if dt > 0: fps_hist.append(1.0/dt)
        fps = sum(fps_hist)/len(fps_hist) if fps_hist else 0.0

        # Overlay (throttled)
        if cfg.show_overlay and (frame_count % cfg.overlay_every_n == 0):
            overlay = draw_overlay(frame_bgr, results, fps, scores)
            cv2.imshow("Dance Contest ROI", overlay)
            if cv2.waitKey(1) == ord('q'):
                break
        else:
            time.sleep(0.001)

    cv2.destroyAllWindows()

if __name__=="__main__":
    run()
