"""Stock posting. The ONLY code path allowed to change stock_balances."""

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core import audit
from app.core.context import get_context
from app.core.errors import bad_request
from app.models.inventory import (
    Item,
    StockBalance,
    StockMovement,
    StockReservation,
    StockTransaction,
)

ZERO = Decimal("0")


def balance(db: Session, item_id: uuid.UUID, location_id: uuid.UUID) -> Decimal:
    q = db.execute(
        select(StockBalance.quantity).where(StockBalance.item_id == item_id, StockBalance.location_id == location_id)
    ).scalar_one_or_none()
    return q if q is not None else ZERO


def reserved(db: Session, item_id: uuid.UUID, location_id: uuid.UUID, exclude_event: uuid.UUID | None = None) -> Decimal:
    q = select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
        StockReservation.item_id == item_id,
        StockReservation.location_id == location_id,
        StockReservation.status == "active",
    )
    if exclude_event is not None:
        q = q.where((StockReservation.event_id.is_(None)) | (StockReservation.event_id != exclude_event))
    return Decimal(db.execute(q).scalar_one())


def available(db: Session, item_id: uuid.UUID, location_id: uuid.UUID, exclude_event: uuid.UUID | None = None) -> Decimal:
    return balance(db, item_id, location_id) - reserved(db, item_id, location_id, exclude_event)


def _changes(txn: StockTransaction) -> list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, Decimal]]:
    """(line_id, item_id, location_id, signed qty) per balance change."""
    out: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, Decimal]] = []
    for ln in txn.lines:
        q = Decimal(ln.quantity)
        if txn.txn_type == "in":
            if not ln.to_location_id or q <= 0:
                raise bad_request("Barang masuk membutuhkan lokasi tujuan dan jumlah positif")
            out.append((ln.id, ln.item_id, ln.to_location_id, q))
        elif txn.txn_type == "out":
            if not ln.from_location_id or q <= 0:
                raise bad_request("Barang keluar membutuhkan lokasi asal dan jumlah positif")
            out.append((ln.id, ln.item_id, ln.from_location_id, -q))
        elif txn.txn_type == "transfer":
            if not ln.from_location_id or not ln.to_location_id or q <= 0:
                raise bad_request("Pemindahan membutuhkan lokasi asal, tujuan dan jumlah positif")
            if ln.from_location_id == ln.to_location_id:
                raise bad_request("Lokasi asal dan tujuan pemindahan tidak boleh sama")
            out.append((ln.id, ln.item_id, ln.from_location_id, -q))
            out.append((ln.id, ln.item_id, ln.to_location_id, q))
        else:  # adjustment / opname: signed quantity at one location
            loc = ln.to_location_id or ln.from_location_id
            if not loc:
                raise bad_request("Penyesuaian membutuhkan lokasi")
            out.append((ln.id, ln.item_id, loc, q))
    return out


def post_transaction(db: Session, txn: StockTransaction) -> None:
    if txn.status == "posted":
        raise bad_request("Transaksi sudah diposting")
    if not txn.lines:
        raise bad_request("Transaksi tidak memiliki baris barang")
    db.flush()
    # Allow the guarded balance table to be written in this DB transaction only.
    db.execute(text("SELECT set_config('playops.stock_posting', 'on', true)"))
    now = datetime.now(UTC)
    actor = get_context().user_id
    changes = _changes(txn)
    # Lock in a stable order to avoid deadlocks between concurrent postings.
    for line_id, item_id, loc_id, qty in sorted(changes, key=lambda c: (str(c[1]), str(c[2]))):
        db.execute(
            text("INSERT INTO stock_balances (item_id, location_id, quantity, updated_at) "
                 "VALUES (:i, :l, 0, now()) ON CONFLICT DO NOTHING"),
            {"i": item_id, "l": loc_id},
        )
        bal = db.execute(
            select(StockBalance).where(StockBalance.item_id == item_id, StockBalance.location_id == loc_id)
            .with_for_update()
        ).scalar_one()
        db.refresh(bal)
        new_qty = Decimal(bal.quantity) + qty
        if qty < 0:
            free = new_qty - reserved(db, item_id, loc_id, exclude_event=txn.event_id)
            if new_qty < 0 or (txn.txn_type in ("out", "transfer") and free < 0):
                item = db.get(Item, item_id)
                raise bad_request(
                    f"Stok tidak mencukupi untuk {item.name if item else item_id}: "
                    f"tersedia {available(db, item_id, loc_id, txn.event_id)}, diminta {-qty}",
                    "insufficient_stock",
                )
        bal.quantity = new_qty
        bal.updated_at = now
        db.add(StockMovement(id=uuid.uuid4(), transaction_id=txn.id, line_id=line_id, item_id=item_id,
                             location_id=loc_id, quantity_change=qty, balance_after=new_qty,
                             occurred_at=now, actor_user_id=actor))
    # Issuing stock to an event consumes that event's reservations.
    if txn.txn_type == "out" and txn.event_id:
        issued: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = defaultdict(lambda: ZERO)
        for _, item_id, loc_id, qty in changes:
            issued[(item_id, loc_id)] += -qty
        for (item_id, loc_id), qty in issued.items():
            res = db.execute(select(StockReservation).where(
                StockReservation.event_id == txn.event_id, StockReservation.item_id == item_id,
                StockReservation.location_id == loc_id, StockReservation.status == "active")).scalars().all()
            for r in res:
                if qty <= 0:
                    break
                if r.quantity <= qty:
                    qty -= r.quantity
                    r.status = "consumed"
                else:
                    r.quantity = r.quantity - qty
                    qty = ZERO
    db.flush()
    db.execute(text("SELECT set_config('playops.stock_posting', 'off', true)"))
    txn.status = "posted"
    txn.posted_at = now
    txn.posted_by = actor
    db.flush()
    audit.record(db, "post", "stock_transactions", txn.id, after={"code": txn.code, "type": txn.txn_type,
                 "lines": [{"item_id": c[1], "location_id": c[2], "qty": c[3]} for c in changes]})


# ---- approval handlers -------------------------------------------------------------

def _adjust_approved(db: Session, req) -> None:  # type: ignore[no-untyped-def]
    txn = db.get(StockTransaction, req.entity_id)
    if txn and txn.status == "pending_approval":
        post_transaction(db, txn)


def _adjust_rejected(db: Session, req) -> None:  # type: ignore[no-untyped-def]
    txn = db.get(StockTransaction, req.entity_id)
    if txn and txn.status == "pending_approval":
        txn.status = "rejected"


def _opname_approved(db: Session, req) -> None:  # type: ignore[no-untyped-def]
    from datetime import date as _date

    from app.models.inventory import StockOpname, StockTransactionLine
    from app.services.numbering import next_code

    op = db.get(StockOpname, req.entity_id)
    if op is None or op.status != "submitted":
        return
    lines = []
    for ln in op.lines:
        current = balance(db, ln.item_id, op.location_id)
        diff = Decimal(ln.counted_qty) - current
        if diff != 0:
            lines.append(StockTransactionLine(id=uuid.uuid4(), item_id=ln.item_id, to_location_id=op.location_id,
                                              quantity=diff, notes=f"Opname {op.code}: sistem {current}, fisik {ln.counted_qty}"))
    op.status = "approved"
    if lines:
        txn = StockTransaction(id=uuid.uuid4(), code=next_code(db, "OPN"), txn_type="opname", status="draft",
                               txn_date=_date.today(), reference=op.code, opname_id=op.id,
                               reason=f"Hasil stock opname {op.code}", lines=lines)
        db.add(txn)
        db.flush()
        post_transaction(db, txn)


def _opname_rejected(db: Session, req) -> None:  # type: ignore[no-untyped-def]
    from app.models.inventory import StockOpname
    op = db.get(StockOpname, req.entity_id)
    if op and op.status == "submitted":
        op.status = "draft"


def _register() -> None:
    from app.services import approvals
    approvals.register("stock_adjustment", "inventory.approve", _adjust_approved, _adjust_rejected)
    approvals.register("stock_opname", "inventory.approve", _opname_approved, _opname_rejected)


_register()
