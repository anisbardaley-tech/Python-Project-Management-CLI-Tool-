"""Small shared helpers used by the models and service layer."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone


def utc_now() -> str:
    """Return the current UTC time as a compact, ISO-8601 compatible string."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize(value: str) -> str:
    """Normalize a name/title for case-insensitive comparisons."""

    return " ".join(value.strip().split()).casefold()


def clean_text(value: str, label: str) -> str:
    """Validate and tidy a user-supplied text value."""

    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} cannot be empty.")
    return " ".join(value.strip().split())


def new_id(prefix: str) -> str:
    """Create a short, readable unique identifier (e.g. ``u-1a2b3c4d``)."""

    return f"{prefix}-{uuid.uuid4().hex[:8]}"
