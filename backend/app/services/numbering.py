from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


def next_code(db: Session, prefix: str) -> str:
    """Atomic, concurrency-safe document number, e.g. TSK-2026-0001."""
    year = datetime.now(UTC).year
    value = db.execute(
        text(
            "INSERT INTO document_counters (prefix, year, last_value) VALUES (:p, :y, 1) "
            "ON CONFLICT (prefix, year) DO UPDATE SET last_value = document_counters.last_value + 1 "
            "RETURNING last_value"
        ),
        {"p": prefix, "y": year},
    ).scalar_one()
    return f"{prefix}-{year}-{value:04d}"
