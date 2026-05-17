import win32gui


def get_foreground_window() -> int:
    return win32gui.GetForegroundWindow()


def get_window_title(hwnd: int) -> str:
    try:
        title = win32gui.GetWindowText(hwnd)
        return title if title else "(untitled)"
    except Exception:
        return "(unknown)"
