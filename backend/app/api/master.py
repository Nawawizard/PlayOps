"""Master data CRUD. Every list is DB-driven and editable through Settings."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import bad_request, conflict, not_found
from app.models.master import (
    EventType,
    ItemCategory,
    Priority,
    StatusDefinition,
    StorageLocation,
    TaskType,
    Unit,
)
from app.models.org import Department, Position, User, Zone
from app.schemas import master as s
from app.schemas.common import Msg

router = APIRouter(prefix="/master", tags=["master-data"])


def register(path: str, model: Any, in_schema: type[BaseModel], out_schema: type[BaseModel], label: str,
             order: Any = None, update_hook: Any = None, delete_hook: Any = None) -> None:
    order_col = order if order is not None else model.name

    @router.get(f"/{path}", response_model=list[out_schema], name=f"list_{path}")
    def list_(q: str | None = None, include_inactive: bool = False, _: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> list:
        stmt = select(model).order_by(*(order_col if isinstance(order_col, tuple) else (order_col,)))
        if not include_inactive:
            stmt = stmt.where(model.is_active.is_(True))
        if q:
            stmt = stmt.where(or_(model.name.ilike(f"%{q}%"), model.code.ilike(f"%{q}%")))
        return list(db.execute(stmt).scalars())

    @router.get(f"/{path}/{{item_id}}", response_model=out_schema, name=f"get_{path}")
    def get_(item_id: uuid.UUID, _: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Any:
        obj = db.get(model, item_id)
        if not obj:
            raise not_found(label)
        return obj

    @router.post(f"/{path}", response_model=out_schema, status_code=201, name=f"create_{path}")
    def create_(body: in_schema, _: User = Depends(require("master.manage")),  # type: ignore[valid-type]
                db: Session = Depends(get_db)) -> Any:
        obj = model(id=uuid.uuid4(), **body.model_dump())
        if update_hook:
            update_hook(db, None, obj, body.model_dump())
        db.add(obj)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise conflict(f"{label} dengan kode/nama tersebut sudah ada") from exc
        return obj

    @router.put(f"/{path}/{{item_id}}", response_model=out_schema, name=f"update_{path}")
    def update_(item_id: uuid.UUID, body: in_schema, _: User = Depends(require("master.manage")),  # type: ignore[valid-type]
                db: Session = Depends(get_db)) -> Any:
        obj = db.get(model, item_id)
        if not obj:
            raise not_found(label)
        data = body.model_dump()
        if update_hook:
            update_hook(db, obj, obj, data)
        for k, v in data.items():
            setattr(obj, k, v)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise conflict(f"{label} dengan kode/nama tersebut sudah ada") from exc
        return obj

    @router.delete(f"/{path}/{{item_id}}", response_model=Msg, name=f"delete_{path}")
    def delete_(item_id: uuid.UUID, _: User = Depends(require("master.manage")), db: Session = Depends(get_db)) -> Msg:
        obj = db.get(model, item_id)
        if not obj:
            raise not_found(label)
        if delete_hook:
            delete_hook(db, obj)
        try:
            db.delete(obj)
            db.commit()
            return Msg(message=f"{label} dihapus")
        except IntegrityError:
            # Referenced elsewhere: keep history intact, deactivate instead.
            db.rollback()
            obj = db.get(model, item_id)
            obj.is_active = False
            db.commit()
            return Msg(message=f"{label} masih digunakan sehingga dinonaktifkan")


def _status_update(db: Session, existing: StatusDefinition | None, obj: StatusDefinition, data: dict) -> None:
    if existing is not None and existing.is_system:
        if data["code"] != existing.code or data["category"] != existing.category or data["module"] != existing.module:
            raise bad_request("Kode, modul dan kategori status sistem tidak dapat diubah")
        if not data["is_active"]:
            raise bad_request("Status sistem tidak dapat dinonaktifkan")
    if existing is None and data["module"] != "task":
        raise bad_request("Status kustom hanya dapat ditambahkan untuk modul tugas; modul lain memakai workflow tetap")
    if data.get("is_default"):
        for other in db.execute(select(StatusDefinition).where(StatusDefinition.module == data["module"],
                                                               StatusDefinition.is_default.is_(True))).scalars():
            if other is not obj:
                other.is_default = False


def _status_delete(db: Session, obj: StatusDefinition) -> None:
    if obj.is_system:
        raise bad_request("Status sistem tidak dapat dihapus")


register("departments", Department, s.DepartmentIn, s.DepartmentOut, "Departemen")
register("positions", Position, s.PositionIn, s.PositionOut, "Jabatan")
register("zones", Zone, s.ZoneIn, s.ZoneOut, "Zona")
register("item-categories", ItemCategory, s.SimpleIn, s.SimpleOut, "Kategori barang")
register("units", Unit, s.UnitIn, s.UnitOut, "Satuan")
register("storage-locations", StorageLocation, s.StorageLocationIn, s.StorageLocationOut, "Lokasi penyimpanan")
register("event-types", EventType, s.SimpleIn, s.SimpleOut, "Jenis event")
register("task-types", TaskType, s.SimpleIn, s.SimpleOut, "Jenis tugas")
register("priorities", Priority, s.PriorityIn, s.PriorityOut, "Prioritas", order=Priority.level)
register("statuses", StatusDefinition, s.StatusIn, s.StatusOut, "Status",
         order=(StatusDefinition.module, StatusDefinition.sort_order),
         update_hook=_status_update, delete_hook=_status_delete)
