from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import PointsLedger


def get_balance(db: Session, user_id: str) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(PointsLedger.delta), 0)).where(PointsLedger.user_id == user_id)
    )
    return int(total or 0)


def add_points_entry(
    db: Session,
    user_id: str,
    delta: int,
    reason: str,
    reference_id: str | None = None,
) -> PointsLedger:
    entry = PointsLedger(
        user_id=user_id,
        delta=delta,
        reason=reason,
        reference_id=reference_id,
    )
    db.add(entry)
    db.flush()
    return entry
