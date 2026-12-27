"""Rhythm-clock facade over the shared account clock service.

The older API shapes are kept as small adapters so existing tools can read
rhythm state.  All time settlement lives in ``ClockService``.
"""

from app.models.clock import ClockKind
from app.services.clock_service import (
    DEFAULT_ACTIVITY_MINUTES,
    DEFAULT_REST_MINUTES,
    DEFAULT_ROUNDS,
    RECENT_NAME_LIMIT,
    ClockService,
)
from app.services.item_manager import ItemManager


class RhythmManager:
    def __init__(self, db, event_manager, clock_service: ClockService | None = None) -> None:
        self.db = db
        self.event_manager = event_manager
        self.clock_service = clock_service or ClockService(
            db, ItemManager(event_manager), event_manager
        )

    def start_session(
        self,
        owner: str,
        title: str,
        activity_minutes=DEFAULT_ACTIVITY_MINUTES,
        rest_minutes=DEFAULT_REST_MINUTES,
        rounds=DEFAULT_ROUNDS,
    ) -> tuple[dict | None, str]:
        snapshot, message = self.clock_service.start_rhythm(owner, title, activity_minutes, rest_minutes, rounds)
        if snapshot is None:
            return None, message
        return self.clock_service.get_legacy_rhythm(snapshot["active"]), ""

    def get_current(self, owner: str) -> dict | None:
        active = self.clock_service.snapshot(owner)["active"]
        if active is None or active["kind"] != ClockKind.Rhythm:
            return None
        return self.clock_service.get_legacy_rhythm(active)

    def stop_session(self, owner: str, clock_id: int | None = None) -> bool:
        success, _, _ = self.clock_service.stop_rhythm(owner, clock_id)
        return success

    def get_recent_names(self, owner: str, limit: int = RECENT_NAME_LIMIT) -> list[str]:
        return self.clock_service.get_recent_names(owner, limit)

    def get_history(self, owner: str, limit: int = 10) -> list[dict]:
        return self.clock_service.get_history(owner, limit)

    def get_state_text(self, owner: str) -> str:
        return self.clock_service.get_state_text(owner)
