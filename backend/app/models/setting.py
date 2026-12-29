from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserSetting(Base):
    """通用的用户级键值设置。

    业务键由调用方定义（例如天气的 ``weather.api_key``）。设置值统一按文本
    保存，读取方负责解释类型；这样新增设置项不需要再建专用表。
    """

    __tablename__ = "user_setting"

    owner: Mapped[str] = mapped_column(String(15), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
