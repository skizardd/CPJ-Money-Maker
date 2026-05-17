import time
import threading
import pyautogui
import keyboard
import win32gui

# Globals
target_window = None
running = False
paused = False

def set_active_window():
    """Stores the currently active window handle when F9 is pressed."""
    global target_window
    target_window = win32gui.GetForegroundWindow()
    print("✅ Active window set!")

def worker():
    """Background worker that presses E and C every 5 seconds if running and not paused."""
    global running, paused, target_window

    while running:
        if not paused and target_window == win32gui.GetForegroundWindow():
            pyautogui.press("e")
            pyautogui.press("c")
            print("Pressed E then C")
        time.sleep(1)

def start_script():
    """Start the worker thread."""
    global running, paused
    if not running:
        running = True
        paused = False
        threading.Thread(target=worker, daemon=True).start()
        print("▶️ Script started")
    else:
        paused = False
        print("▶️ Script resumed")

def pause_script():
    """Pause the worker."""
    global paused
    paused = True
    print("⏸️ Script paused")

# Key bindings
keyboard.add_hotkey("f9", set_active_window)
keyboard.add_hotkey("delete", start_script)
keyboard.add_hotkey("esc", pause_script)

print("Controls: [F9] set active window | [Delete] start/resume | [Esc] pause")
keyboard.wait("ctrl+q")  # Emergency exitECVZ
