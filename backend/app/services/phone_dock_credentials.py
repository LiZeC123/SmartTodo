"""PhoneDock upload key lifecycle.

Only a SHA-256 digest of the high-entropy bearer token is stored.  Revoked
rows remain in place because historical uploads reference the credential that
first accepted them.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from collections.abc import Callable

import sqlalchemy as sal

from app.models.phone_dock import PhoneDockCredential

TOKEN_PREFIX = "stsk_"
TOKEN_BYTES = 32
TOKEN_HINT_LENGTH = 6


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PhoneDockCredentialManager:
    def __init__(self, db, time_ms: Callable[[], int] | None = None):
        self.db = db
        self.time_ms = time_ms or (lambda: time.time_ns() // 1_000_000)

    def get_status(self, owner: str) -> dict:
        credential = self.get_active(owner)
        if credential is None:
            return {"hasActive": False, "keyHint": None, "createdAtMs": None}
        return {
            "hasActive": True,
            "keyHint": credential.token_hint,
            "createdAtMs": credential.created_at_ms,
        }

    def get_active(self, owner: str) -> PhoneDockCredential | None:
        stmt = sal.select(PhoneDockCredential).where(
            PhoneDockCredential.owner == owner,
            PhoneDockCredential.revoked_at_ms.is_(None),
        )
        return self.db.scalar(stmt)

    def rotate(self, owner: str) -> tuple[str, PhoneDockCredential]:
        now_ms = self.time_ms()
        # Revoke first, then add the replacement in the same transaction.  The
        # partial unique index keeps at most one active key for an owner.
        self.db.execute(
            sal.update(PhoneDockCredential)
            .where(
                PhoneDockCredential.owner == owner,
                PhoneDockCredential.revoked_at_ms.is_(None),
            )
            .values(revoked_at_ms=now_ms)
            .execution_options(synchronize_session=False)
        )
        self.db.expire_all()

        token = f"{TOKEN_PREFIX}{secrets.token_urlsafe(TOKEN_BYTES)}"
        credential = PhoneDockCredential(
            owner=owner,
            token_hash=token_digest(token),
            token_hint=token[-TOKEN_HINT_LENGTH:],
            created_at_ms=now_ms,
        )
        self.db.add(credential)
        self.db.flush()
        return token, credential

    def revoke(self, owner: str) -> bool:
        result = self.db.execute(
            sal.update(PhoneDockCredential)
            .where(
                PhoneDockCredential.owner == owner,
                PhoneDockCredential.revoked_at_ms.is_(None),
            )
            .values(revoked_at_ms=self.time_ms())
            .execution_options(synchronize_session=False)
        )
        changed = result.rowcount > 0
        self.db.flush()
        self.db.expire_all()
        return changed

    def authenticate(self, token: str) -> PhoneDockCredential | None:
        if not token or len(token) > 4096:
            return None
        digest = token_digest(token)
        stmt = sal.select(PhoneDockCredential).where(
            PhoneDockCredential.token_hash == digest,
            PhoneDockCredential.revoked_at_ms.is_(None),
        )
        return self.db.scalar(stmt)
