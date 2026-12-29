from collections.abc import Iterable, Mapping

import sqlalchemy as sal

from app.models.setting import UserSetting


class UserSettingManager:
    """用户级通用键值设置的读写入口。"""

    def __init__(self, db) -> None:
        self.db = db

    def get_value(self, owner: str, key: str, default: str | None = None) -> str | None:
        value = self.db.scalar(
            sal.select(UserSetting.value).where(
                UserSetting.owner == owner,
                UserSetting.key == key,
            )
        )
        return default if value is None else value

    def get_values(self, owner: str, keys: Iterable[str]) -> dict[str, str]:
        wanted = list(keys)
        if not wanted:
            return {}
        rows = self.db.execute(
            sal.select(UserSetting).where(
                UserSetting.owner == owner,
                UserSetting.key.in_(wanted),
            )
        ).scalars()
        return {row.key: row.value for row in rows}

    def set_values(self, owner: str, values: Mapping[str, str]) -> None:
        for key, value in values.items():
            row = self.db.get(UserSetting, (owner, key))
            if row is None:
                self.db.add(UserSetting(owner=owner, key=key, value=value))
            else:
                row.value = value
        self.db.flush()

    def delete_values(self, owner: str, keys: Iterable[str]) -> None:
        wanted = list(keys)
        if not wanted:
            return
        self.db.execute(
            sal.delete(UserSetting).where(
                UserSetting.owner == owner,
                UserSetting.key.in_(wanted),
            )
        )
        self.db.flush()

    def list_owners(self, key: str, value: str) -> list[str]:
        rows = self.db.execute(
            sal.select(UserSetting.owner).where(
                UserSetting.key == key,
                UserSetting.value == value,
            )
        ).scalars()
        return list(rows)
