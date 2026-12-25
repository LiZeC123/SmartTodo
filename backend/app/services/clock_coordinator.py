from app.models.tomato import TomatoStatus
from app.services.rhythm_manager import (
    DEFAULT_ACTIVITY_MINUTES,
    DEFAULT_REST_MINUTES,
    DEFAULT_ROUNDS,
    RhythmManager,
)
from app.services.tomato_manager import TomatoManager


class ClockCoordinator:
    """协调番茄钟和节律时钟的启动，确保两者不会同时进行。"""

    def __init__(self, tomato_manager: TomatoManager, rhythm_manager: RhythmManager) -> None:
        self.tomato_manager = tomato_manager
        self.rhythm_manager = rhythm_manager

    def start_tomato_task(self, xid: int, owner: str) -> tuple[TomatoStatus | None, str]:
        if self.rhythm_manager.get_current(owner) is not None:
            return None, "启动失败: 当前存在进行中的节律时钟"
        return self.tomato_manager.start_task(xid, owner)

    def start_rhythm_session(
        self,
        owner: str,
        title: str,
        activity_minutes=DEFAULT_ACTIVITY_MINUTES,
        rest_minutes=DEFAULT_REST_MINUTES,
        rounds=DEFAULT_ROUNDS,
    ) -> tuple[dict | None, str]:
        if self.tomato_manager.get_task(owner) is not None:
            return None, "启动失败: 当前存在进行中的番茄钟"
        return self.rhythm_manager.start_session(owner, title, activity_minutes, rest_minutes, rounds)
