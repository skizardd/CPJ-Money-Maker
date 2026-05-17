import keyboard


def register(app) -> None:
    keyboard.add_hotkey("f9", app.set_active_window)
    keyboard.add_hotkey("delete", app.start_script)
    keyboard.add_hotkey("esc", app.pause_script)
    keyboard.add_hotkey("end", app.stop_script)
    keyboard.add_hotkey("page up", app.set_mode_coffee)
    keyboard.add_hotkey("page down", app.set_mode_pizza)
    keyboard.add_hotkey("ctrl+q", app.on_quit)


def unregister() -> None:
    try:
        keyboard.unhook_all_hotkeys()
    except Exception:
        pass
