import os
import threading
import tkinter as tk
from tkinter import colorchooser, messagebox

import customtkinter as ctk
from PIL import Image

import src.hotkeys as hotkeys
import src.settings as settings
from src.automation import worker
from src.state import state
from src.theme import (
    DEFAULT_COLORS, DEFAULT_INTERVAL, DEFAULT_INTERVAL_MIN,
    DEFAULT_INTERVAL_MAX, apply_appearance,
)
from src.window_targeting import get_foreground_window, get_window_title

apply_appearance()

_TRAY_ICON_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "tray_icon.png",
)

# ── colour constants used throughout ──────────────────────────────────────────
_ACTIVE   = "#16a34a"   # green-600
_INACTIVE = "#1e293b"   # slate-800
_DANGER   = "#dc2626"   # red-600
_WARN     = "#d97706"   # amber-600
_FG       = "#e2e8f0"   # slate-200


class CompactBar:
    """Small always-on-top floating toolbar — hides the main window while active."""

    def __init__(self, app):
        self._app = app
        self._drag_x = 0
        self._drag_y = 0

        self._win = ctk.CTkToplevel(app.root)
        self._win.overrideredirect(True)
        self._win.attributes("-topmost", True)
        self._win.resizable(False, False)

        screen_w = app.root.winfo_screenwidth()
        self._win.geometry(f"280x56+{screen_w - 290}+10")

        container = ctk.CTkFrame(self._win)
        container.pack(fill="both", expand=True)

        # Drag handle
        drag_handle = ctk.CTkLabel(container, text="⠿", width=20, font=ctk.CTkFont(size=14))
        drag_handle.pack(side="left", padx=2)
        drag_handle.configure(cursor="fleur")
        drag_handle.bind("<Button-1>", self._start_drag)
        drag_handle.bind("<B1-Motion>", self._do_drag)

        # Icon buttons
        self._btn_coffee = ctk.CTkButton(container, text="☕", width=44, height=44,
                                         corner_radius=8, font=ctk.CTkFont(size=20),
                                         command=app.set_mode_coffee)
        self._btn_pizza  = ctk.CTkButton(container, text="🍕", width=44, height=44,
                                         corner_radius=8, font=ctk.CTkFont(size=20),
                                         command=app.set_mode_pizza)
        self._btn_start  = ctk.CTkButton(container, text="▶",  width=44, height=44,
                                         corner_radius=8, font=ctk.CTkFont(size=20),
                                         fg_color=_ACTIVE, command=app.start_script)
        self._btn_pause  = ctk.CTkButton(container, text="⏸", width=44, height=44,
                                         corner_radius=8, font=ctk.CTkFont(size=20),
                                         fg_color=_WARN,   command=app.pause_script)
        self._btn_stop   = ctk.CTkButton(container, text="⏹", width=44, height=44,
                                         corner_radius=8, font=ctk.CTkFont(size=20),
                                         fg_color=_DANGER, command=app.stop_script)

        for btn in (self._btn_coffee, self._btn_pizza, self._btn_start,
                    self._btn_pause, self._btn_stop):
            btn.pack(side="left", padx=2)

        # Expand button
        ctk.CTkButton(container, text="⛶", width=32, height=44,
                      fg_color=_INACTIVE, command=app.toggle_compact).pack(side="left", padx=2)

    def _start_drag(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event):
        x = self._win.winfo_x() + (event.x - self._drag_x)
        y = self._win.winfo_y() + (event.y - self._drag_y)
        self._win.geometry(f"+{x}+{y}")

    def refresh(self):
        with state.lock:
            m       = state.mode
            running = state.running
            paused  = state.paused
            stopped = state.stopped

        self._btn_coffee.configure(fg_color=_ACTIVE if m == "coffee" else _INACTIVE)
        self._btn_pizza.configure( fg_color=_ACTIVE if m == "pizza"  else _INACTIVE)
        self._btn_start.configure( fg_color=_ACTIVE if (running and not paused and not stopped) else "#15803d")
        self._btn_pause.configure( fg_color=_ACTIVE if paused  else _WARN)
        self._btn_stop.configure(  fg_color=_ACTIVE if stopped else _DANGER)

    def destroy(self):
        self._win.destroy()


class App:
    def __init__(self):
        self.root = ctk.CTk()
        self.root.title("CPJ Money Maker")
        self.root.minsize(460, 560)
        self.root.resizable(True, True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_button)

        self._tray = None
        self._tray_thread = None
        self._colors = DEFAULT_COLORS.copy()
        self._compact_bar: "CompactBar | None" = None

        self._build_ui()
        hotkeys.register(self)
        self._try_autoload_preset()
        self._ui_updater()
        self.root.mainloop()

    # ── UI construction ────────────────────────────────────────────────────────

    def _build_ui(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(7, weight=1)

        # Header
        header = ctk.CTkLabel(
            self.root,
            text="☕🍕  CPJ Money Maker",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
        )
        header.grid(row=0, column=0, pady=(18, 6), padx=16, sticky="w")

        # ── Top controls ──
        ctrl = ctk.CTkFrame(self.root, fg_color="transparent")
        ctrl.grid(row=1, column=0, padx=16, pady=(0, 6), sticky="ew")
        ctrl.grid_columnconfigure((0, 1, 2, 3, 4, 5), weight=1)

        self.btn_set_window = ctk.CTkButton(ctrl, text="Set Window", command=self.set_active_window)
        self.btn_start      = ctk.CTkButton(ctrl, text="▶ Start",    command=self.start_script,  fg_color=_ACTIVE)
        self.btn_pause      = ctk.CTkButton(ctrl, text="⏸ Pause",    command=self.pause_script,  fg_color=_WARN)
        self.btn_stop       = ctk.CTkButton(ctrl, text="■ Stop",     command=self.stop_script,   fg_color=_DANGER)
        self.btn_settings   = ctk.CTkButton(ctrl, text="⚙ Settings", command=self.open_settings, fg_color=_INACTIVE)
        self.btn_compact    = ctk.CTkButton(ctrl, text="⬡ Compact",  command=self.toggle_compact, fg_color=_INACTIVE)

        for col, btn in enumerate([self.btn_set_window, self.btn_start, self.btn_pause,
                                   self.btn_stop, self.btn_settings, self.btn_compact]):
            btn.grid(row=0, column=col, padx=3, sticky="ew")

        # ── Mode buttons ──
        mode_row = ctk.CTkFrame(self.root, fg_color="transparent")
        mode_row.grid(row=2, column=0, padx=16, pady=(0, 8), sticky="ew")
        mode_row.grid_columnconfigure((0, 1), weight=1)

        self.btn_coffee = ctk.CTkButton(
            mode_row, text="☕  Coffee  (E → C)",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=48, command=self.set_mode_coffee, fg_color=_INACTIVE,
        )
        self.btn_pizza = ctk.CTkButton(
            mode_row, text="🍕  Pizza  (E → Z)",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=48, command=self.set_mode_pizza, fg_color=_INACTIVE,
        )
        self.btn_coffee.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self.btn_pizza.grid( row=0, column=1, padx=(4, 0), sticky="ew")

        # ── Counter strip ──
        counter_frame = ctk.CTkFrame(self.root, corner_radius=8)
        counter_frame.grid(row=3, column=0, padx=16, pady=(0, 8), sticky="ew")
        counter_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.lbl_coffee = ctk.CTkLabel(counter_frame, text="☕ 0",
                                       font=ctk.CTkFont(size=16, weight="bold"))
        self.lbl_pizza  = ctk.CTkLabel(counter_frame, text="🍕 0",
                                       font=ctk.CTkFont(size=16, weight="bold"))
        self.btn_reset  = ctk.CTkButton(counter_frame, text="Reset", width=72,
                                        fg_color=_INACTIVE, command=self.reset_counters)

        self.lbl_coffee.grid(row=0, column=0, padx=12, pady=10, sticky="w")
        self.lbl_pizza.grid( row=0, column=1, padx=12, pady=10, sticky="w")
        self.btn_reset.grid( row=0, column=3, padx=12, pady=10, sticky="e")

        # ── Status bar ──
        self.lbl_state = ctk.CTkLabel(
            self.root,
            text="● Stopped  |  Mode: —  |  Target: None",
            font=ctk.CTkFont(size=11),
            anchor="w",
        )
        self.lbl_state.grid(row=4, column=0, padx=20, pady=(0, 6), sticky="ew")

        # ── Interval panel ──
        interval_outer = ctk.CTkFrame(self.root, corner_radius=8)
        interval_outer.grid(row=5, column=0, padx=16, pady=(0, 8), sticky="ew")
        interval_outer.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(interval_outer, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkLabel(top, text="Interval Mode", font=ctk.CTkFont(weight="bold")).pack(side="left")

        self._interval_mode_var = ctk.StringVar(value="Static")
        self._seg = ctk.CTkSegmentedButton(
            top, values=["Static", "Variable"],
            variable=self._interval_mode_var,
            command=self._on_interval_mode_change,
        )
        self._seg.pack(side="right")

        # Static panel
        self._static_frame = ctk.CTkFrame(interval_outer, fg_color="transparent")
        self._static_frame.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkLabel(self._static_frame, text="Every").pack(side="left")
        self._static_var = tk.DoubleVar(value=state.interval_seconds)
        self._static_entry = ctk.CTkEntry(self._static_frame, width=64, textvariable=self._static_var)
        self._static_entry.pack(side="left", padx=6)
        ctk.CTkLabel(self._static_frame, text="seconds").pack(side="left")
        self._static_entry.bind("<FocusOut>", lambda _: self._apply_static_interval())
        self._static_entry.bind("<Return>",   lambda _: self._apply_static_interval())

        # Variable panel (hidden by default)
        self._variable_frame = ctk.CTkFrame(interval_outer, fg_color="transparent")
        ctk.CTkLabel(self._variable_frame, text="Min").pack(side="left")
        self._var_min = tk.DoubleVar(value=state.interval_min)
        self._min_entry = ctk.CTkEntry(self._variable_frame, width=56, textvariable=self._var_min)
        self._min_entry.pack(side="left", padx=4)
        ctk.CTkLabel(self._variable_frame, text="s     Max").pack(side="left")
        self._var_max = tk.DoubleVar(value=state.interval_max)
        self._max_entry = ctk.CTkEntry(self._variable_frame, width=56, textvariable=self._var_max)
        self._max_entry.pack(side="left", padx=4)
        ctk.CTkLabel(self._variable_frame, text="s").pack(side="left")
        for e in (self._min_entry, self._max_entry):
            e.bind("<FocusOut>", lambda _: self._apply_variable_interval())
            e.bind("<Return>",   lambda _: self._apply_variable_interval())

        # ── Legend ──
        legend_text = (
            "F9 → Set window   Delete → Start   Esc → Pause\n"
            "End → Stop   PgUp → Coffee   PgDn → Pizza   Ctrl+Q → Quit"
        )
        legend = ctk.CTkLabel(
            self.root, text=legend_text,
            font=ctk.CTkFont(family="Consolas", size=10),
            justify="left", text_color="#64748b",
        )
        legend.grid(row=6, column=0, padx=20, pady=(0, 14), sticky="ew")

    # ── Interval helpers ───────────────────────────────────────────────────────

    def _on_interval_mode_change(self, value: str):
        with state.lock:
            state.interval_mode = value.lower()
        if value == "Static":
            self._variable_frame.pack_forget()
            self._static_frame.pack(fill="x", padx=10, pady=(0, 8))
        else:
            self._static_frame.pack_forget()
            self._variable_frame.pack(fill="x", padx=10, pady=(0, 8))

    def _apply_static_interval(self):
        try:
            val = max(0.1, min(float(self._static_var.get()), 60.0))
        except Exception:
            val = DEFAULT_INTERVAL
        self._static_var.set(round(val, 1))
        with state.lock:
            state.interval_seconds = val

    def _apply_variable_interval(self):
        try:
            lo = max(0.1, float(self._var_min.get()))
        except Exception:
            lo = DEFAULT_INTERVAL_MIN
        try:
            hi = max(0.1, float(self._var_max.get()))
        except Exception:
            hi = DEFAULT_INTERVAL_MAX
        self._var_min.set(round(lo, 1))
        self._var_max.set(round(hi, 1))
        with state.lock:
            state.interval_min = lo
            state.interval_max = hi

    # ── Controls ───────────────────────────────────────────────────────────────

    def set_active_window(self):
        with state.lock:
            state.target_window = get_foreground_window()
        self._refresh_state_label()

    def set_mode_coffee(self):
        with state.lock:
            state.mode = "coffee"
        self._refresh_mode_buttons()
        self._refresh_state_label()

    def set_mode_pizza(self):
        with state.lock:
            state.mode = "pizza"
        self._refresh_mode_buttons()
        self._refresh_state_label()

    def start_script(self):
        with state.lock:
            if not state.worker_thread_started:
                threading.Thread(target=worker, daemon=True).start()
                state.worker_thread_started = True
            state.running = True
            state.paused = False
            state.stopped = False
        self._refresh_state_label()

    def pause_script(self):
        with state.lock:
            state.paused = True
        self._refresh_state_label()

    def stop_script(self):
        with state.lock:
            state.running = False
            state.paused = False
            state.stopped = True
        self._refresh_state_label()

    def reset_counters(self):
        with state.lock:
            state.counts["coffee"] = 0
            state.counts["pizza"] = 0

    # ── Settings dialog ────────────────────────────────────────────────────────

    def open_settings(self):
        dlg = ctk.CTkToplevel(self.root)
        dlg.title("Settings")
        dlg.resizable(False, False)
        dlg.grab_set()

        def color_row(label: str, key: str):
            row = ctk.CTkFrame(dlg, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=5)
            ctk.CTkLabel(row, text=label, width=160, anchor="w").pack(side="left")
            preview = tk.Canvas(row, width=36, height=20, highlightthickness=1,
                                highlightbackground="#475569", bg=self._colors.get(key, "#000000"))
            preview.pack(side="left", padx=8)

            def pick(k=key, pv=preview):
                _, hexcolor = colorchooser.askcolor(color=self._colors[k], title=f"Pick {label}")
                if hexcolor:
                    self._colors[k] = hexcolor
                    pv.configure(bg=hexcolor)

            ctk.CTkButton(row, text="Choose…", width=80, command=pick,
                          fg_color=_INACTIVE).pack(side="left")

        color_row("Window Background", "window_bg")
        color_row("Text",              "text")
        color_row("Active Button",     "button_active_bg")
        color_row("Inactive Button",   "button_inactive_bg")
        color_row("Counter Strip",     "counter_bg")

        ctk.CTkFrame(dlg, height=1, fg_color="#334155").pack(fill="x", padx=16, pady=8)

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkButton(btn_row, text="Save Preset",     command=self.save_preset,                        fg_color=_ACTIVE).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="Load Preset",     command=lambda: self.load_preset(show_msg=True), fg_color=_INACTIVE).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="Reset Defaults",  command=self.reset_to_defaults,                  fg_color=_DANGER).pack(side="left")

        hint = ctk.CTkLabel(dlg, text=f"Preset: {settings.PRESET_PATH}",
                            font=ctk.CTkFont(size=9), text_color="#64748b")
        hint.pack(anchor="w", padx=16, pady=(0, 10))

    # ── Preset helpers ─────────────────────────────────────────────────────────

    def save_preset(self):
        with state.lock:
            iv = state.interval_seconds
            im = state.interval_mode
            lo = state.interval_min
            hi = state.interval_max
        try:
            settings.save_preset(self._colors, iv, im, lo, hi)
            messagebox.showinfo("Saved", f"Preset saved to:\n{settings.PRESET_PATH}")
        except Exception as e:
            messagebox.showerror("Save Failed", str(e))

    def load_preset(self, show_msg=False):
        try:
            data = settings.load_preset()
        except FileNotFoundError:
            if show_msg:
                messagebox.showwarning("Load Preset", "No preset file found.")
            return
        except Exception as e:
            if show_msg:
                messagebox.showerror("Load Failed", str(e))
            return

        self._colors.update(data["colors"])
        with state.lock:
            state.interval_seconds = data["interval_seconds"]
            state.interval_mode    = data["interval_mode"]
            state.interval_min     = data["interval_min"]
            state.interval_max     = data["interval_max"]

        self._static_var.set(round(data["interval_seconds"], 1))
        self._var_min.set(round(data["interval_min"], 1))
        self._var_max.set(round(data["interval_max"], 1))
        self._interval_mode_var.set(data["interval_mode"].capitalize())
        self._on_interval_mode_change(data["interval_mode"].capitalize())

        if show_msg:
            messagebox.showinfo("Loaded", "Preset applied.")

    def reset_to_defaults(self):
        self._colors = DEFAULT_COLORS.copy()
        with state.lock:
            state.interval_seconds = DEFAULT_INTERVAL
            state.interval_mode    = "static"
            state.interval_min     = DEFAULT_INTERVAL_MIN
            state.interval_max     = DEFAULT_INTERVAL_MAX
        self._static_var.set(DEFAULT_INTERVAL)
        self._var_min.set(DEFAULT_INTERVAL_MIN)
        self._var_max.set(DEFAULT_INTERVAL_MAX)
        self._interval_mode_var.set("Static")
        self._on_interval_mode_change("Static")
        messagebox.showinfo("Reset", "Defaults restored.")

    def _try_autoload_preset(self):
        self.load_preset(show_msg=False)

    # ── UI refresh ─────────────────────────────────────────────────────────────

    def _ui_updater(self):
        with state.lock:
            c = state.counts["coffee"]
            p = state.counts["pizza"]
        self.lbl_coffee.configure(text=f"☕  {c}")
        self.lbl_pizza.configure(text=f"🍕  {p}")
        self._refresh_mode_buttons()
        self._refresh_state_label()
        if self._compact_bar is not None:
            self._compact_bar.refresh()
        self.root.after(150, self._ui_updater)

    def _refresh_mode_buttons(self):
        with state.lock:
            m = state.mode
        self.btn_coffee.configure(fg_color=_ACTIVE   if m == "coffee" else _INACTIVE)
        self.btn_pizza.configure( fg_color=_ACTIVE   if m == "pizza"  else _INACTIVE)

    def _refresh_state_label(self):
        with state.lock:
            running = state.running
            paused  = state.paused
            stopped = state.stopped
            m       = state.mode
            tgt     = state.target_window

        if stopped or not running:
            dot, status = "⬛", "Stopped"
        elif paused:
            dot, status = "⏸", "Paused"
        else:
            dot, status = "🟢", "Running"

        mode_str = "☕ COFFEE" if m == "coffee" else ("🍕 PIZZA" if m == "pizza" else "—")
        tgt_str  = get_window_title(tgt) if tgt else "None"
        self.lbl_state.configure(text=f"{dot} {status}  |  {mode_str}  |  {tgt_str}")

    # ── Tray ───────────────────────────────────────────────────────────────────

    def _on_close_button(self):
        self._minimize_to_tray()

    def _minimize_to_tray(self):
        try:
            import pystray
        except ImportError:
            self.on_quit()
            return

        self.root.withdraw()

        icon_img = self._load_tray_image()

        menu = pystray.Menu(
            pystray.MenuItem("Restore", self._restore_from_tray, default=True),
            pystray.MenuItem("Quit",    lambda: self.root.after(0, self.on_quit)),
        )
        self._tray = pystray.Icon("CPJ Money Maker", icon_img, "CPJ Money Maker", menu)
        self._tray_thread = threading.Thread(target=self._tray.run, daemon=True)
        self._tray_thread.start()

    def _restore_from_tray(self, *_):
        if self._tray:
            self._tray.stop()
            self._tray = None
        self.root.after(0, self.root.deiconify)

    @staticmethod
    def _load_tray_image() -> Image.Image:
        if os.path.exists(_TRAY_ICON_PATH):
            resample = getattr(Image, "Resampling", Image).LANCZOS
            return Image.open(_TRAY_ICON_PATH).resize((64, 64), resample)
        # Fallback: generate a simple coloured square
        img = Image.new("RGBA", (64, 64), (22, 163, 74, 255))
        return img

    # ── Compact mode ──────────────────────────────────────────────────────────

    def toggle_compact(self):
        if self._compact_bar is None:
            self.root.withdraw()
            self._compact_bar = CompactBar(self)
        else:
            self._compact_bar.destroy()
            self._compact_bar = None
            self.root.deiconify()

    # ── Quit ───────────────────────────────────────────────────────────────────

    def on_quit(self):
        hotkeys.unregister()
        if self._tray:
            try:
                self._tray.stop()
            except Exception:
                pass
        self.root.after(50, self.root.destroy)
