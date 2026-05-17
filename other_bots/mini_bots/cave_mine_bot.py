import threading
import time
import random
from dataclasses import dataclass
from typing import Optional, Tuple, List

import numpy as np
import pyautogui as pag
import keyboard
import cv2
import mss

# ============== SETTINGS ==============
MOVE_INTERVAL_SEC = 60                 # how long to dig at each spot
MAX_BROWN_PROBE_TRIES = 25             # retries to find a dirt spot
SAMPLE_BOX = 6                        # pixel box for sampling under cursor
MOUSE_MOVE_MS = 100                    # mouse move duration
CONN_SCAN_INTERVAL = 10               # seconds between pop-up scans

# Connection Lost detection:
# Put a cropped image called connection_lost_template.png next to the script to enable template matching.
TEMPLATE_FILE = "connection_lost_template.png"
TEMPLATE_MATCH_THRESH = 0.87

# Fallback orange detection is now OFF by default to avoid false positives.
ENABLE_ORANGE_HEURISTIC = True        # set True only if template not available
ORANGE_HSV_LOW  = (5, 120, 130)
ORANGE_HSV_HIGH = (20, 255, 255)
ORANGE_RATIO_THRESH = 0.02             # 2% of frame as orange -> likely popup
# ======================================

pag.FAILSAFE = True  # mouse to top-left aborts

@dataclass
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    def width(self) -> int: return self.right - self.left
    def height(self) -> int: return self.bottom - self.top

class Overlay(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self._msg = "Idle"
        self._run = True
    def run(self):
        last = ""
        while self._run:
            if self._msg != last:
                print(self._msg, flush=True); last = self._msg
            time.sleep(0.2)
    def set(self, text: str): self._msg = text
    def stop(self): self._run = False

def grab_box(left, top, width, height) -> np.ndarray:
    with mss.mss() as sct:
        img = np.array(sct.grab({"left": left, "top": top, "width": width, "height": height}))
    return img[:, :, :3]  # BGRA->BGR

class ConnectionWatcher(threading.Thread):
    def __init__(self, stop_event: threading.Event, game_rect: Optional[Rect]):
        super().__init__(daemon=True)
        self.stop_event = stop_event
        self.game_rect = game_rect
        self.template_gray = None
        try:
            t = cv2.imread(TEMPLATE_FILE, cv2.IMREAD_COLOR)
            if t is not None:
                self.template_gray = cv2.cvtColor(t, cv2.COLOR_BGR2GRAY)
                print("[Watcher] Template found. Using template matching.")
            else:
                print("[Watcher] No template present. ", end="")
                if ENABLE_ORANGE_HEURISTIC:
                    print("Using orange heuristic (may false-alarm).")
                else:
                    print("Watcher disabled (no heuristic).")
        except Exception:
            print("[Watcher] Error loading template. Watcher may be disabled.")

    def frame(self) -> np.ndarray:
        if self.game_rect:
            return grab_box(self.game_rect.left, self.game_rect.top, self.game_rect.width(), self.game_rect.height())
        # fallback: full primary monitor
        with mss.mss() as sct:
            mon = sct.monitors[1]
        return grab_box(mon["left"], mon["top"], mon["width"], mon["height"])

    def detect(self, frame_bgr: np.ndarray) -> bool:
        if self.template_gray is not None:
            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
            res = cv2.matchTemplate(gray, self.template_gray, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, _ = cv2.minMaxLoc(res)
            return max_val >= TEMPLATE_MATCH_THRESH
        if ENABLE_ORANGE_HEURISTIC:
            hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array(ORANGE_HSV_LOW), np.array(ORANGE_HSV_HIGH))
            ratio = (mask > 0).mean()
            return ratio > ORANGE_RATIO_THRESH
        return False

    def run(self):
        if self.template_gray is None and not ENABLE_ORANGE_HEURISTIC:
            return  # disabled
        while not self.stop_event.is_set():
            try:
                f = self.frame()
                if self.detect(f):
                    print("[Watcher] Connection Lost detected. Stopping bot.")
                    self.stop_event.set()
                    break
            except Exception:
                pass
            time.sleep(CONN_SCAN_INTERVAL)

class DirtColorModel:
    """
    Learns dirt HSV range from user samples (F6). Keeps expanding min/max bands.
    """
    def __init__(self):
        self.samples: List[np.ndarray] = []
        self.low: Optional[np.ndarray]  = None
        self.high: Optional[np.ndarray] = None

    def learn_from_point(self, x: int, y: int):
        half = SAMPLE_BOX // 2
        img = grab_box(x - half, y - half, SAMPLE_BOX, SAMPLE_BOX)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        self.samples.append(hsv.reshape(-1, 3))
        data = np.vstack(self.samples)
        mean = data.mean(axis=0)
        std  = data.std(axis=0)
        # widen the band (2.5 std) and clamp to HSV bounds
        low  = np.maximum(mean - 2.5 * std - 10, [0, 0, 0])
        high = np.minimum(mean + 2.5 * std + 10, [179, 255, 255])
        self.low  = low.astype(np.uint8)
        self.high = high.astype(np.uint8)
        print(f"[Learn] Updated HSV low={tuple(self.low)} high={tuple(self.high)} (samples={len(self.samples)})")

    def is_dirt(self, x: int, y: int) -> bool:
        if self.low is None or self.high is None:
            return False
        half = SAMPLE_BOX // 2
        img = grab_box(x - half, y - half, SAMPLE_BOX, SAMPLE_BOX)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.low, self.high)
        ratio = (mask > 0).mean()
        return ratio >= 0.55

class CaveMineBot:
    def __init__(self):
        self.game_rect: Optional[Rect] = None
        self.dirt_rect: Optional[Rect] = None
        self.running = False
        self.stop_event = threading.Event()
        self.overlay = Overlay()
        self.dirt_model = DirtColorModel()

        keyboard.add_hotkey('f9', self._capture_corner, args=('game',))
        keyboard.add_hotkey('f7', self._capture_corner, args=('dirt',))
        keyboard.add_hotkey('f6', self._learn_dirt_here)
        keyboard.add_hotkey('delete', self.toggle_run)
        keyboard.add_hotkey('esc', self.stop)

        self._pending_corners = {"game": [], "dirt": []}

    def _capture_corner(self, which: str):
        x, y = pag.position()
        self._pending_corners[which].append((x, y))
        print(f"[Calibrate] Marked {which} corner at {x},{y} ({len(self._pending_corners[which])}/2)")
        if len(self._pending_corners[which]) == 2:
            (x1, y1), (x2, y2) = self._pending_corners[which]
            r = Rect(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
            if which == 'game':
                self.game_rect = r
                print(f"[Calibrate] Game area set: {self.game_rect}")
            else:
                self.dirt_rect = r
                print(f"[Calibrate] Dirt area set: {self.dirt_rect}")
            self._pending_corners[which] = []

    def _learn_dirt_here(self):
        x, y = pag.position()
        self.dirt_model.learn_from_point(x, y)

    def _random_point_in_dirt(self) -> Tuple[int, int]:
        assert self.dirt_rect is not None, "Set the dirt area first (F7 twice)."
        margin = 12
        return (random.randint(self.dirt_rect.left + margin,  self.dirt_rect.right - margin),
                random.randint(self.dirt_rect.top  + margin,  self.dirt_rect.bottom - margin))

    def _move_and_dig(self) -> Optional[Tuple[int, int]]:
        for _ in range(MAX_BROWN_PROBE_TRIES):
            x, y = self._random_point_in_dirt()
            if self.dirt_model.is_dirt(x, y):
                pag.moveTo(x, y, duration=MOUSE_MOVE_MS / 1000.0)
                pag.click()
                time.sleep(3.5)
                keyboard.send('d')
                return (x, y)
        print("[Probe] Couldn’t find a valid dirt patch. Try F6 on a few dirt spots.")
        return None

    def toggle_run(self):
        if self.running:
            self.stop(); return
        if not self.game_rect or not self.dirt_rect:
            print("Please calibrate: F9 x2 (GAME) and F7 x2 (DIRT) first.")
            return
        if self.dirt_model.low is None:
            print("Tip: Hover a good dirt patch and press F6 once or twice to teach the color.")
        self.running = True
        self.stop_event.clear()
        if not self.overlay.is_alive():
            self.overlay.start()
        watcher = ConnectionWatcher(self.stop_event, self.game_rect)
        watcher.start()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        start_ts = time.time()
        while not self.stop_event.is_set() and self.running:
            self.overlay.set("Searching dirt…")
            pos = self._move_and_dig()
            if pos is None:
                self.overlay.set("No dirt found. Waiting 2s and retrying…")
                time.sleep(2)
                continue
            x, y = pos
            self.overlay.set(f"DIGGING at ({x},{y}) • Next move in {MOVE_INTERVAL_SEC}s")
            # countdown
            for i in range(MOVE_INTERVAL_SEC, 0, -1):
                if self.stop_event.is_set() or not self.running: break
                self.overlay.set(f"DIGGING at ({x},{y}) • Next in {i}s • Elapsed {int(time.time()-start_ts)}s")
                time.sleep(1)
        self.running = False
        self.overlay.set("Stopped.")

    def stop(self):
        self.stop_event.set()
        self.running = False
        self.overlay.set("Stopping…")
        time.sleep(0.2)

if __name__ == "__main__":
    print("=== Cave Mine Bot (learned-dirt edition) ===")
    print("Hotkeys:")
    print("  F9      – mark GAME area (top-left, then bottom-right)")
    print("  F7      – mark DIRT area (top-left, then bottom-right)")
    print("  F6      – learn the current dirt color under your cursor")
    print("  Delete  – start/stop bot")
    print("  Esc     – emergency stop")
    print("\nTo enable pop-up detection, add 'connection_lost_template.png' next to this script "
          f"or set ENABLE_ORANGE_HEURISTIC = True (risk of false positives).")
    CaveMineBot()
    # keep process alive for hotkeys
    try:
        while True: time.sleep(0.5)
    except KeyboardInterrupt:
        pass
