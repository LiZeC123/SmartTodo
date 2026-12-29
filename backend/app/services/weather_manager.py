from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import requests

from app.services.event_log_manager import EventManager
from app.services.user_setting_manager import UserSettingManager
from app.tools.log import logger
from app.tools.time import now as current_now

AMAP_WEATHER_URL = "https://restapi.amap.com/v3/weather/weatherInfo"
WEATHER_REQUEST_TIMEOUT = (3, 5)
MAX_API_KEY_LENGTH = 256
CITY_CODE_PATTERN = re.compile(r"^\d{6}$")
WEATHER_ENABLED_KEY = "weather.enabled"
WEATHER_CITY_KEY = "weather.city_code"
WEATHER_API_KEY = "weather.api_key"
WEATHER_SETTING_KEYS = (WEATHER_ENABLED_KEY, WEATHER_CITY_KEY, WEATHER_API_KEY)

AMAP_ERROR_MESSAGES = {
    "10001": "高德 Key 无效或已过期",
    "10003": "高德 Key 的调用量已用完",
    "10004": "高德接口访问过于频繁",
    "10009": "高德 Key 与 Web 服务 API 平台不匹配",
    "10019": "高德 Key 的并发数超限",
}


class WeatherError(Exception):
    """A user-presentable weather failure without request secrets."""

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class WeatherReport:
    city: str
    province: str
    date: str
    day_weather: str
    night_weather: str
    day_temp: str
    night_temp: str
    day_wind: str
    night_wind: str
    day_power: str
    night_power: str
    report_time: str


class WeatherManager:
    def __init__(
        self,
        db,
        event_manager: EventManager,
        *,
        http_get: Callable | None = None,
        now: Callable[[], datetime] = current_now,
        setting_manager: UserSettingManager | None = None,
    ) -> None:
        self.db = db
        self.event_manager = event_manager
        self.http_get = http_get or requests.get
        self.now = now
        self.setting_manager = setting_manager or UserSettingManager(db)

    # ------------------------------------------------------------------
    # Settings (the API key is write-only)
    # ------------------------------------------------------------------

    def get_setting_values(self, owner: str) -> dict[str, str]:
        return self.setting_manager.get_values(owner, WEATHER_SETTING_KEYS)

    def get_settings_view(self, owner: str) -> dict:
        values = self.get_setting_values(owner)
        return {
            "enabled": values.get(WEATHER_ENABLED_KEY) == "1",
            "cityCode": values.get(WEATHER_CITY_KEY, ""),
            "hasApiKey": bool(values.get(WEATHER_API_KEY)),
        }

    def save_setting(
        self,
        owner: str,
        *,
        enabled: bool,
        city_code,
        api_key=None,
    ) -> tuple[dict | None, str]:
        if not isinstance(enabled, bool):
            return None, "启用状态必须为布尔值"

        city = str(city_code or "").strip()
        if city and not CITY_CODE_PATTERN.fullmatch(city):
            return None, "城市编码必须是 6 位数字 adcode"
        if enabled and not city:
            return None, "启用天气功能前请填写城市编码"

        if api_key is not None and not isinstance(api_key, str):
            return None, "高德 Key 必须为文本"
        new_key = (api_key or "").strip()
        if len(new_key) > MAX_API_KEY_LENGTH:
            return None, f"高德 Key 不能超过 {MAX_API_KEY_LENGTH} 个字符"

        values = self.get_setting_values(owner)
        existing_key = values.get(WEATHER_API_KEY, "")
        if enabled and not new_key and not existing_key:
            return None, "启用天气功能前请填写高德 Web 服务 Key"

        if not enabled and not city and not new_key and not values:
            return self.get_settings_view(owner), ""

        updates = {
            WEATHER_ENABLED_KEY: "1" if enabled else "0",
            WEATHER_CITY_KEY: city,
        }
        if new_key:
            updates[WEATHER_API_KEY] = new_key
        self.setting_manager.set_values(owner, updates)
        return self.get_settings_view(owner), ""

    def clear_setting(self, owner: str) -> dict:
        self.setting_manager.delete_values(owner, WEATHER_SETTING_KEYS)
        return self.get_settings_view(owner)

    # ------------------------------------------------------------------
    # AMap request and parsing
    # ------------------------------------------------------------------

    def _request_weather(self, api_key: str, city_code: str) -> dict:
        params = {
            "key": api_key,
            "city": city_code,
            "extensions": "all",
            "output": "JSON",
        }
        try:
            response = self.http_get(
                AMAP_WEATHER_URL,
                params=params,
                timeout=WEATHER_REQUEST_TIMEOUT,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            # Never log the exception text: a requests HTTPError can contain
            # the full URL including the API key.
            logger.warning("高德天气接口请求失败: %s", type(exc).__name__)
            raise WeatherError("天气接口请求失败，请稍后重试") from None

        try:
            payload = response.json()
        except ValueError:
            raise WeatherError("天气接口返回了无法解析的数据") from None
        if not isinstance(payload, dict):
            raise WeatherError("天气接口返回了无法解析的数据")
        if str(payload.get("status")) != "1" or str(payload.get("infocode")) != "10000":
            code = str(payload.get("infocode") or "")
            message = AMAP_ERROR_MESSAGES.get(code, "高德天气接口返回错误")
            raise WeatherError(message, code or None)
        return payload

    def _parse_report(self, payload: dict) -> WeatherReport:
        forecasts = payload.get("forecasts")
        if not isinstance(forecasts, list) or not forecasts:
            raise WeatherError("高德天气接口未返回预报数据")
        forecast = forecasts[0]
        if not isinstance(forecast, dict):
            raise WeatherError("高德天气接口未返回预报数据")

        casts = forecast.get("casts")
        if not isinstance(casts, list):
            raise WeatherError("高德天气接口未返回预报数据")
        today = self.now().strftime("%Y-%m-%d")
        cast = next(
            (item for item in casts if isinstance(item, dict) and str(item.get("date") or "") == today),
            None,
        )
        if cast is None:
            raise WeatherError("高德天气接口未返回今天的预报")

        required = {
            "dayweather": "白天天气",
            "nightweather": "夜间天气",
            "daytemp": "白天温度",
            "nighttemp": "夜间温度",
            "daywind": "白天风向",
            "nightwind": "夜间风向",
            "daypower": "白天风力",
            "nightpower": "夜间风力",
        }
        values = {key: str(cast.get(key) or "").strip() for key in required}
        missing = [label for key, label in required.items() if not values[key]]
        if missing:
            raise WeatherError("高德天气接口返回的当天预报不完整: " + "、".join(missing))

        return WeatherReport(
            city=str(forecast.get("city") or "").strip(),
            province=str(forecast.get("province") or "").strip(),
            date=today,
            day_weather=values["dayweather"],
            night_weather=values["nightweather"],
            day_temp=values["daytemp"],
            night_temp=values["nighttemp"],
            day_wind=values["daywind"],
            night_wind=values["nightwind"],
            day_power=values["daypower"],
            night_power=values["nightpower"],
            report_time=str(forecast.get("reporttime") or "").strip(),
        )

    def fetch_report(self, api_key: str, city_code: str) -> WeatherReport:
        return self._parse_report(self._request_weather(api_key, city_code))

    @staticmethod
    def format_report(report: WeatherReport) -> str:
        city = report.city or "未知城市"
        month, day = report.date[5:7], report.date[8:10]
        return (
            f"今日天气（高德，{city}，{int(month)}月{int(day)}日）："
            f"白天{report.day_weather}，夜间{report.night_weather}；"
            f"白天气温 {report.day_temp}℃，夜间气温 {report.night_temp}℃；"
            f"白天 {report.day_wind} {report.day_power}级，"
            f"夜间 {report.night_wind} {report.night_power}级。"
            f"预报发布时间 {report.report_time}。"
        )

    # ------------------------------------------------------------------
    # Scheduled injection and debug command
    # ------------------------------------------------------------------

    def write_daily_weather(self) -> None:
        owners = self.setting_manager.list_owners(WEATHER_ENABLED_KEY, "1")
        for owner in owners:
            values = self.get_setting_values(owner)
            try:
                report = self.fetch_report(
                    values.get(WEATHER_API_KEY, ""),
                    values.get(WEATHER_CITY_KEY, ""),
                )
                text = self.format_report(report)
            except WeatherError as exc:
                logger.warning(
                    "每日天气任务失败: owner=%s code=%s message=%s",
                    owner,
                    exc.code or "-",
                    exc.message,
                )
                continue
            except Exception as exc:  # keep one bad response from blocking other users
                logger.warning("每日天气任务出现意外错误: owner=%s type=%s", owner, type(exc).__name__)
                continue
            self.event_manager.add_event_log(owner, text)

    def debug_weather(self, owner: str) -> str:
        """Run the real weather fetch for the assistant debug command.

        This does not add an event log and does not touch assistant history.
        """
        values = self.get_setting_values(owner)
        api_key = values.get(WEATHER_API_KEY, "")
        city_code = values.get(WEATHER_CITY_KEY, "")
        if not api_key or not city_code:
            return "天气调试失败：请先在设置页填写高德 Web 服务 Key 和城市编码并启用天气功能。"
        try:
            payload = self._request_weather(api_key, city_code)
            report = self._parse_report(payload)
        except WeatherError as exc:
            suffix = f"（错误码 {exc.code}）" if exc.code else ""
            return f"天气调试失败：{exc.message}{suffix}"

        disabled_hint = (
            "" if values.get(WEATHER_ENABLED_KEY) == "1" else "\n（提示：天气功能当前未启用。）"
        )
        return (
            "天气调试成功（仅测试，未写入事件日志或对话记录）：\n"
            + self.format_report(report)
            + disabled_hint
            + "\n\n高德原始返回：\n"
            + json.dumps(payload, ensure_ascii=False, indent=2)
        )
