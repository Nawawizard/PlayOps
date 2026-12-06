import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core.context import set_reason
from app.core.db import get_db
from app.core.deps import require, require_any
from app.core.errors import bad_request, conflict, not_found
from app.models.event import Event
from app.models.inventory import (
    Asset,
    Item,
    StockBalance,
    StockMovement,
    StockOpname,
    StockOpnameLine,
    StockReservation,
    StockTransaction,
    StockTransactionLine,
)
from app.models.master import StorageLocation
from app.models.org import User
from app.schemas.common import Msg, Page
from app.schemas.inventory import (
    AssetIn,
    AssetOut,
    BalanceOut,
    ItemIn,
    ItemOut,
    MovementOut,
    OpnameCountIn,
    OpnameIn,
    OpnameOut,
    ReservationListOut,
    TxnIn,
    TxnOut,
)
from app.services import approvals
from app.services import inventory as inv
from app.services.numbering import next_code

router = APIRouter(prefix="/inventory", tags=["inventory"])
PREFIX = {"in": "GRN", "out": "GIS", "transfer": "TRF", "adjustment": "ADJ"}

on_hand_sq = (select(StockBalance.item_id, func.sum(StockBalance.quantity).label("qty"))
              .group_by(StockBalance.item_id).subquery())
reserved_sq = (select(StockReservation.item_id, func.sum(StockReservation.quantity).label("qty"))
               .where(StockReservation.status == "active").group_by(StockReservation.item_id).subquery())


def _item_out(item: Item, on_hand: Decimal | None, reserved: Decimal | None) -> ItemOut:
    oh, rs = Decimal(on_hand or 0), Decimal(reserved or 0)
    return ItemOut.model_validate(item).model_copy(update={
        "on_hand": oh, "reserved": rs, "available": oh - rs, "is_low": oh < item.min_stock})


# ---- items ----------------------------------------------------------------------------

@router.get("/items", response_model=Page[ItemOut])
def list_items(q: str | None = None, category_id: uuid.UUID | None = None, item_type: str | None = None,
               low_stock: bool = False, include_inactive: bool = False, params: PageParams = Depends(),
               _: User = Depends(require_any("inventory.read", "event.manage", "maintenance.manage", "maintenance.work")),
               db: Session = Depends(get_db)) -> dict:
    stmt = (select(Item, on_hand_sq.c.qty, reserved_sq.c.qty)
            .outerjoin(on_hand_sq, on_hand_sq.c.item_id == Item.id)
            .outerjoin(reserved_sq, reserved_sq.c.item_id == Item.id).order_by(Item.name))
    if not include_inactive:
        stmt = stmt.where(Item.is_active.is_(True))
    if q:
        stmt = stmt.where(or_(Item.name.ilike(f"%{q}%"), Item.sku.ilike(f"%{q}%")))
    if category_id:
        stmt = stmt.where(Item.category_id == category_id)
    if item_type:
        stmt = stmt.where(Item.item_type == item_type)
    if low_stock:
        stmt = stmt.where(func.coalesce(on_hand_sq.c.qty, 0) < Item.min_stock)
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.limit(params.size).offset((params.page - 1) * params.size)).unique().all()
    return {"items": [_item_out(i, oh, rs) for i, oh, rs in rows], "total": total, "page": params.page,
            "size": params.size}


@router.post("/items", response_model=ItemOut, status_code=201)
def create_item(body: ItemIn, _: User = Depends(require("inventory.manage")), db: Session = Depends(get_db)) -> ItemOut:
    item = Item(id=uuid.uuid4(), **body.model_dump())
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("SKU sudah digunakan") from exc
    db.refresh(item)
    return _item_out(item, Decimal(0), Decimal(0))


@router.get("/items/{item_id}", response_model=ItemOut)
def get_item(item_id: uuid.UUID, _: User = Depends(require("inventory.read")), db: Session = Depends(get_db)) -> ItemOut:
    row = db.execute(select(Item, on_hand_sq.c.qty, reserved_sq.c.qty)
                     .outerjoin(on_hand_sq, on_hand_sq.c.item_id == Item.id)
                     .outerjoin(reserved_sq, reserved_sq.c.item_id == Item.id).where(Item.id == item_id)).unique().first()
    if not row:
        raise not_found("Barang")
    return _item_out(*row)


@router.put("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: uuid.UUID, body: ItemIn, _: User = Depends(require("inventory.manage")),
                db: Session = Depends(get_db)) -> ItemOut:
    item = db.get(Item, item_id)
    if not item:
        raise not_found("Barang")
    for k, v in body.model_dump().items():
        setattr(item, k, v)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("SKU sudah digunakan") from exc
    return get_item(item_id, _, db)


# ---- balances & ledger --------------------------------------------------------------------

@router.get("/balances", response_model=list[BalanceOut])
def balances(item_id: uuid.UUID | None = None, location_id: uuid.UUID | None = None,
             _: User = Depends(require_any("inventory.read", "event.manage", "maintenance.manage", "maintenance.work")),
             db: Session = Depends(get_db)) -> list[BalanceOut]:
    stmt = (select(StockBalance, Item, StorageLocation).join(Item, Item.id == StockBalance.item_id)
            .join(StorageLocation, StorageLocation.id == StockBalance.location_id).order_by(Item.name, StorageLocation.name))
    if item_id:
        stmt = stmt.where(StockBalance.item_id == item_id)
    if location_id:
        stmt = stmt.where(StockBalance.location_id == location_id)
    out = []
    for b, item, loc in db.execute(stmt).unique().all():
        rs = inv.reserved(db, item.id, loc.id)
        out.append(BalanceOut(item_id=item.id, item_name=item.name, sku=item.sku, unit=item.unit.name,
                              location_id=loc.id, location_name=loc.name, quantity=b.quantity, reserved=rs,
                              available=b.quantity - rs, min_stock=item.min_stock))
    return out


@router.get("/movements", response_model=Page[MovementOut])
def movements(item_id: uuid.UUID | None = None, location_id: uuid.UUID | None = None, params: PageParams = Depends(),
              _: User = Depends(require("inventory.read")), db: Session = Depends(get_db)) -> dict:
    stmt = (select(StockMovement, StockTransaction, Item.name, StorageLocation.name, User.full_name)
            .join(StockTransaction, StockTransaction.id == StockMovement.transaction_id)
            .join(Item, Item.id == StockMovement.item_id)
            .join(StorageLocation, StorageLocation.id == StockMovement.location_id)
            .outerjoin(User, User.id == StockMovement.actor_user_id)
            .order_by(StockMovement.occurred_at.desc()))
    if item_id:
        stmt = stmt.where(StockMovement.item_id == item_id)
    if location_id:
        stmt = stmt.where(StockMovement.location_id == location_id)
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.limit(params.size).offset((params.page - 1) * params.size)).all()
    items = [MovementOut(id=m.id, occurred_at=m.occurred_at, transaction_id=t.id, transaction_code=t.code,
                         txn_type=t.txn_type, item_id=m.item_id, item_name=iname, location_id=m.location_id,
                         location_name=lname, quantity_change=m.quantity_change, balance_after=m.balance_after,
                         actor_name=uname) for m, t, iname, lname, uname in rows]
    return {"items": items, "total": total, "page": params.page, "size": params.size}


# ---- transactions -----------------------------------------------------------------------------

def _txn_out(db: Session, t: StockTransaction) -> TxnOut:
    name = db.execute(select(User.full_name).where(User.id == t.created_by)).scalar_one_or_none() if t.created_by else None
    return TxnOut.model_validate(t).model_copy(update={"created_by_name": name})


@router.get("/transactions", response_model=Page[TxnOut])
def list_txns(txn_type: str | None = None, status: str | None = None, event_id: uuid.UUID | None = None,
              date_from: date | None = None, date_to: date | None = None, q: str | None = None,
              params: PageParams = Depends(), _: User = Depends(require("inventory.read")),
              db: Session = Depends(get_db)) -> dict:
    stmt = select(StockTransaction).order_by(StockTransaction.created_at.desc())
    if txn_type:
        stmt = stmt.where(StockTransaction.txn_type == txn_type)
    if status:
        stmt = stmt.where(StockTransaction.status == status)
    if event_id:
        stmt = stmt.where(StockTransaction.event_id == event_id)
    if date_from:
        stmt = stmt.where(StockTransaction.txn_date >= date_from)
    if date_to:
        stmt = stmt.where(StockTransaction.txn_date <= date_to)
    if q:
        stmt = stmt.where(or_(StockTransaction.code.ilike(f"%{q}%"), StockTransaction.reference.ilike(f"%{q}%")))
    return paginate(db, stmt, params, transform=lambda t: _txn_out(db, t))


@router.post("/transactions", response_model=TxnOut, status_code=201)
def create_txn(body: TxnIn, user: User = Depends(require("inventory.transact")), db: Session = Depends(get_db)) -> TxnOut:
    if body.txn_type == "adjustment" and not (body.reason and body.reason.strip()):
        raise bad_request("Alasan penyesuaian stok wajib diisi")
    if body.event_id and db.get(Event, body.event_id) is None:
        raise bad_request("Event tidak valid")
    for ln in body.lines:
        item = db.get(Item, ln.item_id)
        if item is None or not item.is_active:
            raise bad_request("Barang tidak valid atau nonaktif")
        if body.txn_type != "adjustment" and ln.quantity <= 0:
            raise bad_request("Jumlah harus lebih dari 0")
    set_reason(body.reason)
    txn = StockTransaction(
        id=uuid.uuid4(), code=next_code(db, PREFIX[body.txn_type]), txn_type=body.txn_type, status="draft",
        txn_date=body.txn_date or date.today(), reference=body.reference, notes=body.notes, reason=body.reason,
        event_id=body.event_id,
        lines=[StockTransactionLine(id=uuid.uuid4(), **ln.model_dump()) for ln in body.lines])
    db.add(txn)
    db.flush()
    if body.txn_type == "adjustment":
        # adjustments always need approval before stock changes
        inv._changes(txn)  # validate shape now
        txn.status = "pending_approval"
        approvals.create_request(db, "stock_adjustment", "stock_transactions", txn.id,
                                 f"Penyesuaian stok {txn.code}", payload={"reason": body.reason,
                                                                          "lines": len(body.lines)},
                                 department_id=user.department_id)
    elif body.post:
        inv.post_transaction(db, txn)
    db.commit()
    return _txn_out(db, txn)


@router.get("/transactions/{txn_id}", response_model=TxnOut)
def get_txn(txn_id: uuid.UUID, _: User = Depends(require("inventory.read")), db: Session = Depends(get_db)) -> TxnOut:
    t = db.get(StockTransaction, txn_id)
    if not t:
        raise not_found("Transaksi")
    return _txn_out(db, t)


@router.post("/transactions/{txn_id}/post", response_model=TxnOut)
def post_txn(txn_id: uuid.UUID, _: User = Depends(require("inventory.transact")), db: Session = Depends(get_db)) -> TxnOut:
    t = db.execute(select(StockTransaction).where(StockTransaction.id == txn_id).with_for_update()).scalar_one_or_none()
    if not t:
        raise not_found("Transaksi")
    if t.status != "draft" or t.txn_type in ("adjustment", "opname"):
        raise bad_request("Hanya transaksi draft (masuk/keluar/pindah) yang dapat diposting")
    inv.post_transaction(db, t)
    db.commit()
    return _txn_out(db, t)


@router.post("/transactions/{txn_id}/cancel", response_model=TxnOut)
def cancel_txn(txn_id: uuid.UUID, _: User = Depends(require("inventory.transact")), db: Session = Depends(get_db)) -> TxnOut:
    t = db.get(StockTransaction, txn_id)
    if not t:
        raise not_found("Transaksi")
    if t.status != "draft":
        raise bad_request("Transaksi yang sudah diposting tidak dapat dibatalkan; buat transaksi koreksi")
    t.status = "cancelled"
    db.commit()
    return _txn_out(db, t)


@router.get("/reservations", response_model=list[ReservationListOut])
def reservations(status: str = "active", item_id: uuid.UUID | None = None,
                 _: User = Depends(require("inventory.read")), db: Session = Depends(get_db)) -> list:
    stmt = (select(StockReservation, Item.name, StorageLocation.name, Event.name)
            .join(Item, Item.id == StockReservation.item_id)
            .join(StorageLocation, StorageLocation.id == StockReservation.location_id)
            .outerjoin(Event, Event.id == StockReservation.event_id)
            .where(StockReservation.status == status).order_by(StockReservation.created_at.desc()))
    if item_id:
        stmt = stmt.where(StockReservation.item_id == item_id)
    return [ReservationListOut(id=r.id, item_id=r.item_id, item_name=i, location_id=r.location_id, location_name=loc,
                               event_id=r.event_id, event_name=e, quantity=r.quantity, status=r.status,
                               created_at=r.created_at) for r, i, loc, e in db.execute(stmt).all()]


# ---- stock opname ---------------------------------------------------------------------------

@router.get("/opnames", response_model=Page[OpnameOut])
def list_opnames(status: str | None = None, params: PageParams = Depends(), _: User = Depends(require("inventory.read")),
                 db: Session = Depends(get_db)) -> dict:
    stmt = select(StockOpname).order_by(StockOpname.created_at.desc())
    if status:
        stmt = stmt.where(StockOpname.status == status)
    return paginate(db, stmt, params)


@router.post("/opnames", response_model=OpnameOut, status_code=201)
def create_opname(body: OpnameIn, _: User = Depends(require("inventory.transact")), db: Session = Depends(get_db)) -> StockOpname:
    loc = db.get(StorageLocation, body.location_id)
    if loc is None:
        raise bad_request("Lokasi tidak valid")
    if body.item_ids:
        item_ids = body.item_ids
    else:
        item_ids = list(db.execute(select(StockBalance.item_id).where(StockBalance.location_id == loc.id)).scalars())
    if not item_ids:
        raise bad_request("Tidak ada barang untuk dihitung di lokasi ini; pilih barang secara manual")
    op = StockOpname(id=uuid.uuid4(), code=next_code(db, "SOP"), location_id=loc.id,
                     opname_date=body.opname_date or date.today(), notes=body.notes, status="draft")
    op.lines = [StockOpnameLine(id=uuid.uuid4(), item_id=i, system_qty=inv.balance(db, i, loc.id),
                                counted_qty=inv.balance(db, i, loc.id)) for i in dict.fromkeys(item_ids)]
    db.add(op)
    db.commit()
    db.refresh(op)
    return op


@router.get("/opnames/{opname_id}", response_model=OpnameOut)
def get_opname(opname_id: uuid.UUID, _: User = Depends(require("inventory.read")), db: Session = Depends(get_db)) -> StockOpname:
    op = db.get(StockOpname, opname_id)
    if not op:
        raise not_found("Stock opname")
    return op


@router.put("/opnames/{opname_id}/counts", response_model=OpnameOut)
def count(opname_id: uuid.UUID, body: list[OpnameCountIn], _: User = Depends(require("inventory.transact")),
          db: Session = Depends(get_db)) -> StockOpname:
    op = db.get(StockOpname, opname_id)
    if not op:
        raise not_found("Stock opname")
    if op.status != "draft":
        raise bad_request("Stock opname sudah dikirim")
    lines = {ln.id: ln for ln in op.lines}
    for c in body:
        ln = lines.get(c.line_id)
        if ln is None:
            raise bad_request("Baris opname tidak valid")
        ln.counted_qty, ln.notes = c.counted_qty, c.notes
    db.commit()
    return op


@router.post("/opnames/{opname_id}/submit", response_model=OpnameOut)
def submit_opname(opname_id: uuid.UUID, user: User = Depends(require("inventory.transact")),
                  db: Session = Depends(get_db)) -> StockOpname:
    op = db.get(StockOpname, opname_id)
    if not op:
        raise not_found("Stock opname")
    if op.status != "draft":
        raise bad_request("Stock opname sudah dikirim")
    op.status = "submitted"
    diffs = sum(1 for ln in op.lines if ln.counted_qty != ln.system_qty)
    approvals.create_request(db, "stock_opname", "stock_opnames", op.id, f"Stock opname {op.code} ({op.location.name})",
                             payload={"lines": len(op.lines), "differences": diffs}, department_id=user.department_id)
    db.commit()
    return op


# ---- assets --------------------------------------------------------------------------------

@router.get("/assets", response_model=Page[AssetOut])
def list_assets(q: str | None = None, status: str | None = None, zone_id: uuid.UUID | None = None,
                condition: str | None = None, custodian_user_id: uuid.UUID | None = None,
                params: PageParams = Depends(),
                _: User = Depends(require_any("inventory.read", "maintenance.read")), db: Session = Depends(get_db)) -> dict:
    stmt = select(Asset).order_by(Asset.asset_tag)
    if q:
        stmt = stmt.where(or_(Asset.name.ilike(f"%{q}%"), Asset.asset_tag.ilike(f"%{q}%"),
                              Asset.serial_number.ilike(f"%{q}%")))
    if status:
        stmt = stmt.where(Asset.status == status)
    if zone_id:
        stmt = stmt.where(Asset.zone_id == zone_id)
    if condition:
        stmt = stmt.where(Asset.condition == condition)
    if custodian_user_id:
        stmt = stmt.where(Asset.custodian_user_id == custodian_user_id)
    return paginate(db, stmt, params, transform=lambda a: asset_out(db, a))


def asset_out(db: Session, a: Asset) -> AssetOut:
    name = db.execute(select(User.full_name).where(User.id == a.custodian_user_id)).scalar_one_or_none() \
        if a.custodian_user_id else None
    return AssetOut.model_validate(a).model_copy(update={"custodian_name": name})


def _check_custodian(db: Session, user_id: uuid.UUID | None) -> None:
    if user_id is not None:
        u = db.get(User, user_id)
        if u is None or u.status != "active":
            raise bad_request("Penanggung jawab aset tidak ditemukan atau tidak aktif")


@router.get("/assets/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: uuid.UUID, _: User = Depends(require_any("inventory.read", "maintenance.read")),
              db: Session = Depends(get_db)) -> AssetOut:
    a = db.get(Asset, asset_id)
    if not a:
        raise not_found("Aset")
    return asset_out(db, a)


@router.post("/assets", response_model=AssetOut, status_code=201)
def create_asset(body: AssetIn, _: User = Depends(require("inventory.manage")), db: Session = Depends(get_db)) -> AssetOut:
    _check_custodian(db, body.custodian_user_id)
    a = Asset(id=uuid.uuid4(), **body.model_dump())
    db.add(a)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Tag aset sudah digunakan") from exc
    return asset_out(db, a)


@router.put("/assets/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: uuid.UUID, body: AssetIn, _: User = Depends(require("inventory.manage")),
                 db: Session = Depends(get_db)) -> AssetOut:
    a = db.get(Asset, asset_id)
    if not a:
        raise not_found("Aset")
    _check_custodian(db, body.custodian_user_id)
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Tag aset sudah digunakan") from exc
    return asset_out(db, a)


@router.get("/summary")
def summary(_: User = Depends(require("inventory.read")), db: Session = Depends(get_db)) -> dict:
    low = db.execute(select(func.count()).select_from(
        select(Item.id).outerjoin(on_hand_sq, on_hand_sq.c.item_id == Item.id)
        .where(Item.is_active.is_(True), func.coalesce(on_hand_sq.c.qty, 0) < Item.min_stock).subquery())).scalar_one()
    return {
        "items": db.execute(select(func.count()).select_from(Item).where(Item.is_active.is_(True))).scalar_one(),
        "low_stock": low,
        "pending_adjustments": db.execute(select(func.count()).select_from(StockTransaction)
                                          .where(StockTransaction.status == "pending_approval")).scalar_one(),
        "active_reservations": db.execute(select(func.count()).select_from(StockReservation)
                                          .where(StockReservation.status == "active")).scalar_one(),
        "assets_broken": db.execute(select(func.count()).select_from(Asset)
                                    .where(Asset.status.in_(("broken", "maintenance")))).scalar_one(),
        "as_of": datetime.now(UTC),
    }


@router.delete("/assets/{asset_id}", response_model=Msg)
def retire_asset(asset_id: uuid.UUID, _: User = Depends(require("inventory.manage")), db: Session = Depends(get_db)) -> Msg:
    a = db.get(Asset, asset_id)
    if not a:
        raise not_found("Aset")
    a.status = "retired"
    db.commit()
    return Msg(message="Aset dinonaktifkan (retired)")
