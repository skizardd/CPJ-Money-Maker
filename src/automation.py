import time
import random
import pyautogui

from src.state import state
from src.window_targeting import get_foreground_window


def worker() -> None:
    next_press_at = 0.0

    while True:
        with state.lock:
            running = state.running
            paused = state.paused
            stopped = state.stopped
            mode = state.mode
            target = state.target_window
            interval_mode = state.interval_mode
            interval_sec = state.interval_seconds
            interval_min = state.interval_min
            interval_max = state.interval_max

        if stopped or not running or paused:
            time.sleep(0.1)
            continue

        if (
            mode in ("coffee", "pizza")
            and target is not None
            and target == get_foreground_window()
            and time.time() >= next_press_at
        ):
            if mode == "coffee":
                pyautogui.press("e")
                pyautogui.press("c")
                with state.lock:
                    state.counts["coffee"] += 1
                    n = state.counts["coffee"]
                print(f"Pressed E then C - [ {n} ]")
            else:
                pyautogui.press("e")
                pyautogui.press("z")
                with state.lock:
                    state.counts["pizza"] += 1
                    n = state.counts["pizza"]
                print(f"Pressed E then Z - [ {n} ]")

            if interval_mode == "variable":
                delay = random.uniform(
                    min(interval_min, interval_max),
                    max(interval_min, interval_max),
                )
            else:
                delay = interval_sec
            next_press_at = time.time() + delay

        time.sleep(0.05)
