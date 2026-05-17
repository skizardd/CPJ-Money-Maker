import time
import threading
import random
import pyautogui
import keyboard
import win32gui

# ===== Globals =====
target_window = None
running = False
paused = False
mode = None  # "coffee" or "pizza"
counts = {"coffee": 0, "pizza": 0, "emoji": 0}
_state_lock = threading.Lock()

# Phrases for break message
BREAK_PHRASES = [
    "thanks for serving me!! brb",
    "thank youuu i appreciate the service",
    "oof im so full gotta take a break rq",
    "i need to goo real quick",
    "wow that was delicious. thanks homies",
]

# ---------- Cadence helpers ----------
def random_interval():
    """
    Random interval between 1.5 and 10 seconds.
    80% chance: 1.5–5.0s
    20% chance: 5.0–10.0s
    """
    return random.uniform(1.0, 3.0) if random.random() < 0.8 else random.uniform(3.0, 5.0)

def schedule_next_emoji(now=None):
    """
    Schedule next emoji press window ~every 2–7 minutes.
    Returns an absolute timestamp.
    """
    if now is None:
        now = time.time()
    return now + random.uniform(120, 420)  # 2–7 minutes

def type_phrase_wpm(text: str, wpm: int = 100):
    """
    Type text at the given words-per-minute rate.
    Standard WPM is based on 5 chars per word.
    """
    per_char_delay = 60.0 / (wpm * 5.0)  # seconds per character
    pyautogui.typewrite(text, interval=per_char_delay)

def maybe_send_break_message():
    """60% chance to send the break message sequence at the start of a break."""
    if random.random() < 0.60:
        phrase = random.choice(BREAK_PHRASES)
        pyautogui.press("enter")
        type_phrase_wpm(phrase, wpm=200)
        pyautogui.press("enter")
        time.sleep(0.2)
        pyautogui.press("enter")
        print(f"💬 Sent break message: {phrase}")
        return True
    return False

# ---------- Controls ----------
def set_active_window():
    """Stores the currently active window handle when F9 is pressed."""
    global target_window
    target_window = win32gui.GetForegroundWindow()
    print("✅ Active window set!")

def set_mode_coffee():
    """Toggle to coffee mode (E then C)."""
    global mode
    with _state_lock:
        mode = "coffee"
    print("☕ Mode set: COFFEE (E then C)")

def set_mode_pizza():
    """Toggle to pizza mode (E then Z)."""
    global mode
    with _state_lock:
        mode = "pizza"
    print("🍕 Mode set: PIZZA (E then Z)")

# ---------- Worker ----------
def worker():
    """Background worker that presses keys on a randomized cadence, with emoji bursts and periodic breaks."""
    global running, paused, target_window, mode, counts

    start_time = time.time()
    next_break_start = start_time + 15 * 120  # every 30 minutes
    break_end = None
    in_break = False

    next_interval = random_interval()
    last_action = 0.0

    next_emoji_time = schedule_next_emoji(start_time)

    while True:
        with _state_lock:
            _running = running
            _paused = paused
            _mode = mode
            _target = target_window

        if not _running:
            time.sleep(0.1)
            continue

        now = time.time()

        # ----- Break scheduler -----
        if in_break:
            if now >= break_end:
                in_break = False
                print("🟢 Break ended. Resuming keypresses.")
                # reset cadence after break to avoid immediate press
                last_action = now
                next_interval = random_interval()
                # ensure we don't instantly trigger emoji after break
                if next_emoji_time < now + 10:
                    next_emoji_time = schedule_next_emoji(now)
            else:
                time.sleep(0.1)
                continue
        else:
            if now >= next_break_start:
                # Enter break mode
                in_break = True
                print("⛔ Starting a 2-minute break.")

                # Optionally send break message (only if target is foreground & not paused)
                if (
                    not _paused
                    and _target is not None
                    and _target == win32gui.GetForegroundWindow()
                ):
                    sent = maybe_send_break_message()
                else:
                    sent = False

                # Start the full 2-minute timer AFTER the message sequence (if any)
                break_start_effective = time.time()
                break_end = break_start_effective + 30  # 2 minutes
                next_break_start = break_start_effective + 10 * 60
                time.sleep(0.1)
                continue

        # ----- Normal operation -----
        if (
            not _paused
            and _mode in ("coffee", "pizza")
            and _target is not None
            and _target == win32gui.GetForegroundWindow()
            and (now - last_action) >= next_interval
        ):
            # Check if it's time for an emoji press (applies to both modes)
            if now >= next_emoji_time:
                pyautogui.press("e")
                pyautogui.press(random.choice(["2", "t"]))
                with _state_lock:
                    counts["emoji"] += 1
                    n = counts["emoji"]
                print(f"🎭 Emoji press (E + 2/T) - [ {n} ]")
                next_emoji_time = schedule_next_emoji(now)
            else:
                # Mode-specific normal sequence
                if _mode == "coffee":
                    pyautogui.press("e")
                    pyautogui.press("c")
                    with _state_lock:
                        counts["coffee"] += 1
                        n = counts["coffee"]
                    print(f"Pressed E then C - [ {n} ]")
                elif _mode == "pizza":
                    pyautogui.press("e")
                    pyautogui.press("z")
                    with _state_lock:
                        counts["pizza"] += 1
                        n = counts["pizza"]
                    print(f"Pressed E then Z - [ {n} ]")

            last_action = now
            next_interval = random_interval()

        time.sleep(0.05)

# ---------- Lifecycle ----------
def start_script():
    """Start or resume the worker loop."""
    global running, paused
    with _state_lock:
        if not running:
            running = True
            paused = False
            threading.Thread(target=worker, daemon=True).start()
            print("▶️ Script started")
        else:
            paused = False
            print("▶️ Script resumed")

def pause_script():
    """Pause the worker loop (does not stop the thread)."""
    global paused
    with _state_lock:
        paused = True
    print("⏸️ Script paused")

# ===== Key bindings =====
keyboard.add_hotkey("f9", set_active_window)     # lock target window
keyboard.add_hotkey("delete", start_script)      # start/resume
keyboard.add_hotkey("esc", pause_script)         # pause

keyboard.add_hotkey("page up", set_mode_coffee)  # Coffee mode
keyboard.add_hotkey("page down", set_mode_pizza) # Pizza mode

print("Controls:")
print("  [F9]        Set active window (target)")
print("  [Delete]    Start / Resume")
print("  [Esc]       Pause")
print("  [Page Up]   Mode: Coffee (E then C)")
print("  [Page Down] Mode: Pizza  (E then Z)")
print("  [Ctrl+Q]    Exit")

keyboard.wait("ctrl+q")
print("Exiting…")
