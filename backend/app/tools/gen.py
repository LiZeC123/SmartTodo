import random
import string
from pathlib import Path

from app.runtime import SECRET_KEY_PATH


def generate_token_str():
    return "".join(random.sample(string.ascii_letters + string.digits, 32))


def get_or_create_secret_key(filepath: str | Path | None = None) -> str:
    filepath = SECRET_KEY_PATH if filepath is None else Path(filepath)
    if filepath.exists():
        with filepath.open() as f:
            return f.read().strip()
    else:
        secret = generate_token_str()
        with filepath.open("w") as f:
            f.write(secret)
        return secret
