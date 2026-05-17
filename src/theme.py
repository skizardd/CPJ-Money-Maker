import customtkinter as ctk

DEFAULT_COLORS = {
    "window_bg": "#0f172a",
    "text": "#e2e8f0",
    "button_active_bg": "#16a34a",
    "button_inactive_bg": "#334155",
    "counter_bg": "#1f2937",
}

DEFAULT_INTERVAL = 2.0
DEFAULT_INTERVAL_MIN = 1.0
DEFAULT_INTERVAL_MAX = 5.0


def apply_appearance():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")
