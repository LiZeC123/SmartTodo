import json
import os
from collections.abc import Iterable

from app.runtime import CONFIG_DIR
from app.tools.log import logger


class ConfigManager:
    def __init__(self):
        config_file = CONFIG_DIR / "config.json"
        if not config_file.exists():
            config_file = CONFIG_DIR / "default.json"
            logger.warning("Load Default Config")

        with config_file.open() as f:
            self.config: dict = json.load(f)

    def try_login(self, username: str, password: str) -> bool:
        users = self.config["USER_INFO"]
        return username in users and users[username]["password"] == password

    def get_roles(self, username: str) -> list[str]:
        users: dict = self.config["USER_INFO"]
        if username in users:
            return users[username]["role"]
        else:
            return []

    def is_admin_user(self, username: str):
        return "ROLE_ADMIN" in self.get_roles(username)

    def get_users_msg_info(self):
        ans = []
        for username, user_config in self.config["USER_INFO"].items():
            email = user_config.get("email")
            qw_hook = user_config.get("qw_hook")
            ans.append((username, email, qw_hook))
        return ans

    def get_llm_info(self):
        info = self.config["LLM_INFO"]
        return info["BASE_URL"], info["API_KEY"], info["MODEL_NAME"]

    def get_tool_llm_info(self):
        info = self.config.get("LLM_TOOL_INFO")
        if info is None:
            logger.warning("配置文件不包含简单工具LLM服务配置, 自动降级使用主模型配置")
            info = self.config["LLM_INFO"]
        return info["BASE_URL"], info["API_KEY"], info["MODEL_NAME"]

    def get_all_users(self) -> Iterable[str]:
        users: dict = self.config["USER_INFO"]
        return users.keys()

    def is_production(self) -> bool:
        return os.environ.get("ENV") == "PROD"
