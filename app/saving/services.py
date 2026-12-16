from dataclasses import dataclass
import hashlib
import json
from typing import Callable
from uuid import UUID

from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from .models import WriteReceipt


@dataclass(frozen=True)
class Receipt:
    status: int
    result_id: UUID
    replayed: bool = False


class KeyReusedError(Exception):
    pass


def make_fingerprint(method: str, path: str, body_bytes: bytes) -> str:
    """Compute SHA-256 fingerprint of canonical HTTP method, path, and body."""
    canonical_body = body_bytes
    if body_bytes:
        try:
            parsed = json.loads(body_bytes.decode("utf-8"))
            canonical_body = json.dumps(
                parsed,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        except (ValueError, UnicodeDecodeError):
            canonical_body = body_bytes
    hasher = hashlib.sha256()
    hasher.update(method.upper().encode("ascii"))
    hasher.update(b"\n")
    hasher.update(path.encode("utf-8"))
    hasher.update(b"\n")
    hasher.update(canonical_body)
    return hasher.hexdigest()


def parse_idempotency_key(raw_value: str | None) -> UUID | None:
    """Parse UUID from Idempotency-Key header, returning None on missing or invalid input."""
    if not raw_value or not isinstance(raw_value, str):
        return None
    stripped = raw_value.strip()
    if not stripped:
        return None
    try:
        return UUID(stripped)
    except ValueError:
        return None


def commit(
    actor_id: UUID,
    key: UUID,
    operation: Callable[[], tuple[int, UUID]],
    fingerprint: str,
) -> Receipt:
    """Execute operation atomically with WriteReceipt or replay/reject an existing key."""
    with transaction.atomic():
        existing = (
            WriteReceipt.objects.select_for_update()
            .filter(actor_id=actor_id, key=key)
            .first()
        )
        if existing is not None:
            if existing.fingerprint != fingerprint:
                raise KeyReusedError
            return Receipt(
                status=existing.status,
                result_id=existing.result_id,
                replayed=True,
            )

        try:
            with transaction.atomic():
                receipt = WriteReceipt.objects.create(
                    actor_id=actor_id,
                    key=key,
                    fingerprint=fingerprint,
                    status=0,
                    result_id=UUID(int=0),
                )
        except IntegrityError as exc:
            if not isinstance(exc.__cause__, UniqueViolation):
                raise
            existing = WriteReceipt.objects.select_for_update().get(
                actor_id=actor_id,
                key=key,
            )
            if existing.fingerprint != fingerprint:
                raise KeyReusedError
            return Receipt(
                status=existing.status,
                result_id=existing.result_id,
                replayed=True,
            )

        status, result_id = operation()
        receipt.status = status
        receipt.result_id = result_id
        receipt.save(update_fields=["status", "result_id"])
        return Receipt(status=status, result_id=result_id, replayed=False)
