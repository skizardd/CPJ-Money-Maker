import threading
import time
import pyautogui
import keyboard
import win32gui
import tkinter as tk
from tkinter import ttk, colorchooser, messagebox

# ======================= Core State =======================
target_window = None
running = False
paused = False
mode = None  # "coffee" or "pizza"
counts = {"coffee": 0, "pizza": 0}
interval_seconds = 5
_state_lock = threading.Lock()
_worker_thread_started = False

# ======================= GUI App ==========================
class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Auto-Order Helper")
        self.root.protocol("WM_DELETE_WINDOW", self.on_quit)

        # ---- Theme (customizable via Settings) ----
        self.colors = {
            "window_bg": "#0f172a",           # slate-900
            "text": "#e2e8f0",                # slate-200
            "button_active_bg": "#16a34a",    # green-600
            "button_inactive_bg": "#334155",  # slate-700
            "counter_bg": "#1f2937",          # gray-800
        }

        self.style = ttk.Style()
        self._apply_theme()

        # ---- Top Title / Header ----
        header = ttk.Label(self.root, text="Auto-Order Helper", font=("Segoe UI", 16, "bold"))
        header.grid(row=0, column=0, columnspan=4, pady=(10, 6), padx=10, sticky="w")

        # ---- Controls Row ----
        self.btn_set_window = ttk.Button(self.root, text="Set Active Window", command=self.set_active_window)
        self.btn_start = ttk.Button(self.root, text="Start", command=self.start_script)
        self.btn_pause = ttk.Button(self.root, text="Pause", command=self.pause_script)
        self.btn_settings = ttk.Button(self.root, text="Settings", command=self.open_settings)

        self.btn_set_window.grid(row=1, column=0, padx=6, pady=6, sticky="ew")
        self.btn_start.grid(row=1, column=1, padx=6, pady=6, sticky="ew")
        self.btn_pause.grid(row=1, column=2, padx=6, pady=6, sticky="ew")
        self.btn_settings.grid(row=1, column=3, padx=6, pady=6, sticky="ew")

        # ---- Mode Buttons ----
        self.btn_coffee = ttk.Button(self.root, text="☕ Coffee (E → C)", command=self.set_mode_coffee)
        self.btn_pizza  = ttk.Button(self.root, text="🍕 Pizza  (E → Z)", command=self.set_mode_pizza)
        self.btn_coffee.grid(row=2, column=0, columnspan=2, padx=6, pady=(0,6), sticky="ew")
        self.btn_pizza.grid(row=2, column=2, columnspan=2, padx=6, pady=(0,6), sticky="ew")

        # ---- Counters ----
        counter_frame = tk.Frame(self.root, bg=self.colors["counter_bg"], bd=0)
        counter_frame.grid(row=3, column=0, columnspan=4, padx=6, pady=6, sticky="ew")
        self.lbl_coffee_count = ttk.Label(counter_frame, text="Coffee Count: 0", font=("Segoe UI", 12, "bold"))
        self.lbl_pizza_count = ttk.Label(counter_frame, text="Pizza Count: 0", font=("Segoe UI", 12, "bold"))
        self.lbl_state = ttk.Label(counter_frame, text="State: Stopped | Mode: — | Target: None", font=("Segoe UI", 10))

        self.lbl_coffee_count.pack(side="left", padx=10, pady=8)
        self.lbl_pizza_count.pack(side="left", padx=10, pady=8)
        self.lbl_state.pack(side="right", padx=10, pady=8)

        # ---- Legend ----
        legend = (
            "Keybinds:\n"
            "  F9        → Set active window\n"
            "  Delete    → Start / Resume\n"
            "  Esc       → Pause\n"
            "  Page Up   → Mode: Coffee (E then C)\n"
            "  Page Down → Mode: Pizza  (E then Z)\n"
            "  Ctrl+Q    → Quit"
        )
        self.legend_box = tk.Text(self.root, height=7, width=52, bg=self.colors["window_bg"], fg=self.colors["text"], bd=0)
        self.legend_box.insert("1.0", legend)
        self.legend_box.configure(state="disabled")
        self.legend_box.grid(row=4, column=0, columnspan=4, padx=6, pady=(0,10), sticky="ew")

        # ---- Responsive columns ----
        for c in range(4):
            self.root.grid_columnconfigure(c, weight=1)

        # ---- Hotkeys ----
        keyboard.add_hotkey("f9", self.set_active_window)
        keyboard.add_hotkey("delete", self.start_script)
        keyboard.add_hotkey("esc", self.pause_script)
        keyboard.add_hotkey("page up", self.set_mode_coffee)
        keyboard.add_hotkey("page down", self.set_mode_pizza)
        keyboard.add_hotkey("ctrl+q", self.on_quit)

        # Start status updater
        self._ui_updater()

    # ---------- Theme ----------
    def _apply_theme(self):
        self.root.configure(bg=self.colors["window_bg"])
        self.style.theme_use("default")
        self.style.configure("TLabel", background=self.colors["window_bg"], foreground=self.colors["text"])
        self.style.configure("TButton", background=self.colors["button_inactive_bg"], foreground=self.colors["text"], padding=8)
        self.style.map("TButton",
            background=[("active", self.colors["button_inactive_bg"])],
            foreground=[("active", self.colors["text"])]
        )

    def _refresh_button_styles(self):
        # Simulate "active" look by changing widget tk-level bg for current mode
        def paint_button(widget, active):
            bg = self.colors["button_active_bg"] if active else self.colors["button_inactive_bg"]
            widget.configure(style="TButton")
            widget.tk.eval(f"{str(widget)} configure -background {bg}")
        with _state_lock:
            m = mode
        paint_button(self.btn_coffee, m == "coffee")
        paint_button(self.btn_pizza,  m == "pizza")

        # Update legend colors and counter frame bg
        self.legend_box.configure(bg=self.colors["window_bg"], fg=self.colors["text"])
        for lbl in (self.lbl_coffee_count, self.lbl_pizza_count, self.lbl_state):
            lbl.configure(style="TLabel")
        self.root.configure(bg=self.colors["window_bg"])

    # ---------- Controls ----------
    def set_active_window(self):
        global target_window
        target_window = win32gui.GetForegroundWindow()
        self._update_state_label()

    def set_mode_coffee(self):
        global mode
        with _state_lock:
            mode = "coffee"
        self._refresh_button_styles()
        self._update_state_label()

    def set_mode_pizza(self):
        global mode
        with _state_lock:
            mode = "pizza"
        self._refresh_button_styles()
        self._update_state_label()

    def start_script(self):
        global running, paused, _worker_thread_started
        with _state_lock:
            if not _worker_thread_started:
                threading.Thread(target=worker, daemon=True).start()
                _worker_thread_started = True
            running = True
            paused = False
        self._update_state_label()

    def pause_script(self):
        global paused
        with _state_lock:
            paused = True
        self._update_state_label()

    # ---------- Settings ----------
    def open_settings(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Settings")
        dlg.configure(bg=self.colors["window_bg"])

        def row(label, key):
            frame = tk.Frame(dlg, bg=self.colors["window_bg"])
            frame.pack(fill="x", padx=10, pady=6)
            ttk.Label(frame, text=label).pack(side="left")
            preview = tk.Canvas(frame, width=40, height=20, highlightthickness=1, highlightbackground="#000")
            preview.pack(side="left", padx=10)
            preview.create_rectangle(0, 0, 40, 20, fill=self.colors[key], outline="")
            def pick():
                _, hexcolor = colorchooser.askcolor(color=self.colors[key], title=f"Pick {label} color")
                if hexcolor:
                    self.colors[key] = hexcolor
                    preview.create_rectangle(0, 0, 40, 20, fill=hexcolor, outline="")
                    self._apply_theme()
                    self._refresh_button_styles()
            ttk.Button(frame, text="Choose…", command=pick).pack(side="left")
        row("Window Background", "window_bg")
        row("Text Color", "text")
        row("Active Button", "button_active_bg")
        row("Inactive Button", "button_inactive_bg")
        row("Counter Strip", "counter_bg")

        ttk.Button(dlg, text="Close", command=dlg.destroy).pack(pady=10)

    # ---------- UI Updates ----------
    def _ui_updater(self):
        # Update counters & state label periodically
        with _state_lock:
            c = counts["coffee"]
            p = counts["pizza"]
        self.lbl_coffee_count.config(text=f"Coffee Count: {c}")
        self.lbl_pizza_count.config(text=f"Pizza Count: {p}")
        self._refresh_button_styles()
        self.root.after(150, self._ui_updater)

    def _update_state_label(self):
        with _state_lock:
            r = "Running" if running and not paused else ("Paused" if running and paused else "Stopped")
            m = "☕ COFFEE" if mode == "coffee" else ("🍕 PIZZA" if mode == "pizza" else "—")
            tgt = self._window_title(target_window) if target_window else "None"
        self.lbl_state.config(text=f"State: {r} | Mode: {m} | Target: {tgt}")

    @staticmethod
    def _window_title(hwnd):
        try:
            title = win32gui.GetWindowText(hwnd)
            return title if title else "(untitled)"
        except Exception:
            return "(unknown)"

    # ---------- Quit ----------
    def on_quit(self):
        try:
            keyboard.unhook_all_hotkeys()
        except Exception:
            pass
        self.root.after(50, self.root.destroy)

# ======================= Worker ==========================
def worker():
    global running, paused, target_window, mode, counts

    last_press = 0.0
    while True:
        with _state_lock:
            _running = running
            _paused = paused
            _mode = mode
            _target = target_window

        if not _running:
            time.sleep(0.1)
            continue

        if (
            not _paused
            and _mode in ("coffee", "pizza")
            and _target is not None
            and _target == win32gui.GetForegroundWindow()
            and (time.time() - last_press) >= interval_seconds
        ):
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
            last_press = time.time()

        time.sleep(0.05)

# ======================= Main ============================
if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    # Initial paint
    app._apply_theme()
    app._refresh_button_styles()
    root.mainloop()
