"""Shared runtime paths and optional local environment loading."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]

# In local development the backend lives in <project>/backend. In the Docker
# image the backend is copied directly to /app, so its parent is the app root.
PROJECT_DIR = BACKEND_DIR.parent if (BACKEND_DIR.parent / "backend").is_dir() else BACKEND_DIR


def _load_dotenv(filepath: Path) -> None:
    """Load simple KEY=VALUE entries without replacing an existing environment."""
    if not filepath.is_file():
        return

    for raw_line in filepath.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or key in os.environ:
            continue

        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = value.replace(r"\n", "\n").replace(r"\t", "\t").replace(r'\"', '"').replace(r"\\", "\\")
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        os.environ[key] = value


_load_dotenv(PROJECT_DIR / ".env")


def _resolve_base_dir() -> Path:
    configured = os.environ.get("SMARTTODO_BASE_DIR", "").strip()
    if not configured:
        return PROJECT_DIR
    base_dir = Path(configured).expanduser()
    if not base_dir.is_absolute():
        base_dir = PROJECT_DIR / base_dir
    return base_dir.resolve()


BASE_DIR = _resolve_base_dir()
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"
FILE_DIR = DATA_DIR / "filebase"
LOG_DIR = DATA_DIR / "log"
DB_PATH = DATA_DIR / "data.db"
DB_URL = f"sqlite:///{DB_PATH.as_posix()}"
SECRET_KEY_PATH = CONFIG_DIR / "secert.txt"
ROLE_CONFIG_PATH = CONFIG_DIR / "role" / "Assistant.csv"


def _prepare_runtime() -> None:
    """Create runtime directories and seed the public default config if needed."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    FILE_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    config_file = CONFIG_DIR / "config.json"
    default_file = CONFIG_DIR / "default.json"
    if not config_file.exists() and not default_file.exists():
        template = PROJECT_DIR / "config" / "default.json"
        if template.is_file() and template.resolve() != default_file.resolve():
            shutil.copyfile(template, default_file)


_prepare_runtime()
