from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import messages


def isoformat_z(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def insert_message(db: Session, payload: Dict[str, Any]) -> Tuple[bool, bool]:
    record = {
        "message_id": payload["message_id"],
        "from_msisdn": payload["from_msisdn"],
        "to_msisdn": payload["to_msisdn"],
        "ts": payload["ts"],
        "text": payload.get("text"),
        "created_at": isoformat_z(datetime.now(timezone.utc)),
    }
    try:
        db.execute(messages.insert().values(**record))
        db.commit()
        return True, False
    except IntegrityError:
        db.rollback()
        return False, True


def get_messages(
    db: Session,
    *,
    limit: int,
    offset: int,
    from_msisdn: Optional[str] = None,
    since: Optional[str] = None,
    q: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    filters = []
    if from_msisdn:
        filters.append(messages.c.from_msisdn == from_msisdn)
    if since:
        filters.append(messages.c.ts >= since)
    if q:
        filters.append(func.lower(messages.c.text).like(f"%{q.lower()}%"))

    base_query = select(messages)
    if filters:
        base_query = base_query.where(and_(*filters))
    base_query = base_query.order_by(messages.c.ts.asc(), messages.c.message_id.asc())

    count_query = select(func.count()).select_from(base_query.subquery())
    total = db.execute(count_query).scalar_one()

    rows = db.execute(base_query.limit(limit).offset(offset)).mappings().all()
    data: List[Dict[str, Any]] = []
    for row in rows:
        data.append(
            {
                "message_id": row["message_id"],
                "from": row["from_msisdn"],
                "to": row["to_msisdn"],
                "ts": row["ts"],
                "text": row["text"],
            }
        )
    return data, total


def get_stats(db: Session) -> Dict[str, Any]:
    total_messages = db.execute(select(func.count()).select_from(messages)).scalar_one()
    senders_count = db.execute(
        select(func.count(func.distinct(messages.c.from_msisdn)))
    ).scalar_one()

    mps_rows = db.execute(
        select(messages.c.from_msisdn.label("from"), func.count().label("count"))
        .group_by(messages.c.from_msisdn)
        .order_by(func.count().desc(), messages.c.from_msisdn.asc())
        .limit(10)
    ).mappings().all()
    messages_per_sender = [
        {"from": row["from"], "count": row["count"]} for row in mps_rows
    ]

    first_ts = db.execute(select(func.min(messages.c.ts))).scalar()
    last_ts = db.execute(select(func.max(messages.c.ts))).scalar()

    return {
        "total_messages": total_messages,
        "senders_count": senders_count,
        "messages_per_sender": messages_per_sender,
        "first_message_ts": first_ts,
        "last_message_ts": last_ts,
    }
