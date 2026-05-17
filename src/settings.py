import json
import os

from src.theme import DEFAULT_COLORS, DEFAULT_INTERVAL, DEFAULT_INTERVAL_MIN, DEFAULT_INTERVAL_MAX

PRESET_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "auto_order_theme.json")

VALID_COLOR_KEYS = set(DEFAULT_COLORS.keys())


def save_preset(colors: dict, interval_seconds: float, interval_mode: str,
                interval_min: float, interval_max: float) -> None:
    data = {
        "colors": {k: colors.get(k, DEFAULT_COLORS[k]) for k in DEFAULT_COLORS},
        "interval_seconds": float(interval_seconds),
        "interval_mode": interval_mode,
        "interval_min": float(interval_min),
        "interval_max": float(interval_max),
    }
    with open(PRESET_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_preset() -> dict:
    with open(PRESET_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)

    colors = {}
    raw_colors = raw.get("colors", {})
    for k, default in DEFAULT_COLORS.items():
        val = raw_colors.get(k, "")
        colors[k] = val if isinstance(val, str) and val.startswith("#") else default

    def _clamp(val, lo, hi, fallback):
        try:
            return max(lo, min(float(val), hi))
        except Exception:
            return fallback

    return {
        "colors": colors,
        "interval_seconds": _clamp(raw.get("interval_seconds", DEFAULT_INTERVAL), 0.1, 60.0, DEFAULT_INTERVAL),
        "interval_mode": raw.get("interval_mode", "static") if raw.get("interval_mode") in ("static", "variable") else "static",
        "interval_min": _clamp(raw.get("interval_min", DEFAULT_INTERVAL_MIN), 0.1, 60.0, DEFAULT_INTERVAL_MIN),
        "interval_max": _clamp(raw.get("interval_max", DEFAULT_INTERVAL_MAX), 0.1, 60.0, DEFAULT_INTERVAL_MAX),
    }
