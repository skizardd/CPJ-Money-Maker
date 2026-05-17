from dataclasses import dataclass, field
from threading import Lock


@dataclass
class BotState:
    target_window: int | None = None
    running: bool = False
    paused: bool = False
    stopped: bool = True
    mode: str | None = None           # "coffee" | "pizza"
    counts: dict = field(default_factory=lambda: {"coffee": 0, "pizza": 0})
    interval_mode: str = "static"     # "static" | "variable"
    interval_seconds: float = 2.0
    interval_min: float = 1.0
    interval_max: float = 5.0
    worker_thread_started: bool = False
    lock: Lock = field(default_factory=Lock)


state = BotState()
