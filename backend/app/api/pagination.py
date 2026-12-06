from typing import Any

from fastapi import Query
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


class PageParams:
    def __init__(self, page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=200)) -> None:
        self.page = page
        self.size = size


def paginate(db: Session, stmt: Select, params: PageParams, transform: Any = None) -> dict[str, Any]:
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.limit(params.size).offset((params.page - 1) * params.size)).unique().scalars().all()
    items = [transform(r) for r in rows] if transform else rows
    return {"items": items, "total": total, "page": params.page, "size": params.size}
