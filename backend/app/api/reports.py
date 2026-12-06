import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.db import get_db
from app.core.deps import require
from app.core.errors import forbidden
from app.models.audit import AuditLog
from app.models.event import Event, EventBudgetItem, EventEvaluation
from app.models.inventory import Asset, Item, StockBalance, StockMovement, StockReservation, StockTransaction
from app.models.maintenance import MaintenanceTicket, WorkOrder
from app.models.master import EventType, StatusDefinition
from app.models.operations import OperationalIssue, OperationalReport
from app.models.org import Department, User, Zone
from app.models.task import Task, task_assignees
from app.services.export import to_pdf, to_xlsx

router = APIRouter(prefix="/reports", tags=["reports"])


def _range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    dt = date_to or date.today()
    df = date_from or (dt - timedelta(days=30))
    return df, dt


def _dt(d: date, end: bool = False) -> datetime:
    return datetime.combine(d + timedelta(days=1) if end else d, time.min, tzinfo=UTC)


def _respond(db: Session, user: User, report: dict[str, Any], fmt: str, name: str) -> Any:
    report["generated_by"] = user.full_name
    if fmt == "json":
        return report
    if "reports.export" not in user.permission_codes:
        raise forbidden("Anda tidak memiliki izin ekspor")
    audit.record(db, "export", "report", name, after={"format": fmt, "rows": len(report["rows"]),
                                                       "subtitle": report.get("subtitle")})
    db.commit()
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if fmt == "xlsx":
        return Response(to_xlsx(report), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         headers={"Content-Disposition": f'attachment; filename="playops-{name}-{stamp}.xlsx"'})
    return Response(to_pdf(report), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="playops-{name}-{stamp}.pdf"'})


Fmt = Query("json", pattern="^(json|xlsx|pdf)$")


@router.get("/events")
def events_report(date_from: date | None = None, date_to: date | None = None, format: str = Fmt,
                  user: User = Depends(require("reports.view")), db: Session = Depends(get_db)) -> Any:
    df, dt = _range(date_from, date_to)
    planned = (select(EventBudgetItem.event_id, func.sum(EventBudgetItem.planned_amount).label("p"),
                      func.sum(EventBudgetItem.actual_amount).label("a")).group_by(EventBudgetItem.event_id).subquery())
    rows = db.execute(
        select(Event, EventType.name, planned.c.p, planned.c.a, EventEvaluation.rating, EventEvaluation.actual_visitors, User.full_name)
        .outerjoin(EventType, EventType.id == Event.event_type_id).outerjoin(planned, planned.c.event_id == Event.id)
        .outerjoin(EventEvaluation, EventEvaluation.event_id == Event.id)
        .outerjoin(User, User.id == Event.pic_user_id)
        .where(Event.start_at < _dt(dt, True), Event.end_at >= _dt(df)).order_by(Event.start_at)).unique().all()
    data = [{"code": e.code, "name": e.name, "type": t, "status": e.status, "start": e.start_at, "end": e.end_at,
             "pic": pic, "expected": e.expected_visitors, "actual": av, "planned": p or Decimal(0),
             "spent": a or Decimal(0), "variance": (p or Decimal(0)) - (a or Decimal(0)),
             "budget_ok": e.budget_approved, "rating": r} for e, t, p, a, r, av, pic in rows]
    by_status: dict[str, int] = defaultdict(int)
    for d in data:
        by_status[d["status"]] += 1
    report = {
        "title": "Laporan Event & Anggaran", "subtitle": f"Periode {df:%d/%m/%Y} – {dt:%d/%m/%Y}",
        "columns": [{"key": k, "label": label} for k, label in [
            ("code", "Kode"), ("name", "Nama Event"), ("type", "Jenis"), ("status", "Status"), ("start", "Mulai"),
            ("pic", "PIC"), ("expected", "Target Pengunjung"), ("actual", "Pengunjung Aktual"),
            ("planned", "Anggaran (Rp)"), ("spent", "Realisasi (Rp)"), ("variance", "Selisih (Rp)"),
            ("budget_ok", "Anggaran Disetujui"), ("rating", "Rating")]],
        "rows": data,
        "summary": {"Jumlah event": len(data), "Total anggaran": sum((d["planned"] for d in data), Decimal(0)),
                    "Total realisasi": sum((d["spent"] for d in data), Decimal(0)),
                    **{f"Status {k}": v for k, v in by_status.items()}},
    }
    return _respond(db, user, report, format, "event")


@router.get("/budget")
def budget_report(date_from: date | None = None, date_to: date | None = None, format: str = Fmt,
                  user: User = Depends(require("reports.view")), db: Session = Depends(get_db)) -> Any:
    df, dt = _range(date_from, date_to)
    rows = db.execute(
        select(Event.code, Event.name, EventBudgetItem.category, EventBudgetItem.description,
               EventBudgetItem.planned_amount, EventBudgetItem.actual_amount)
        .join(Event, Event.id == EventBudgetItem.event_id)
        .where(Event.start_at < _dt(dt, True), Event.end_at >= _dt(df), Event.status != "cancelled")
        .order_by(Event.start_at, EventBudgetItem.category)).all()
    data = [{"code": c, "event": n, "category": cat, "description": d, "planned": p, "actual": a, "variance": p - a}
            for c, n, cat, d, p, a in rows]
    by_cat: dict[str, Decimal] = defaultdict(Decimal)
    for d in data:
        by_cat[d["category"]] += d["actual"]
    report = {"title": "Laporan Anggaran Event", "subtitle": f"Periode {df:%d/%m/%Y} – {dt:%d/%m/%Y}",
              "columns": [{"key": k, "label": label} for k, label in [
                  ("code", "Kode"), ("event", "Event"), ("category", "Kategori"), ("description", "Uraian"),
                  ("planned", "Rencana (Rp)"), ("actual", "Realisasi (Rp)"), ("variance", "Selisih (Rp)")]],
              "rows": data,
              "summary": {"Total rencana": sum((d["planned"] for d in data), Decimal(0)),
                          "Total realisasi": sum((d["actual"] for d in data), Decimal(0)),
                          **{f"Realisasi {k}": v for k, v in by_cat.items()}}}
    return _respond(db, user, report, format, "anggaran")


@router.get("/inventory")
def inventory_report(date_from: date | None = None, date_to: date | None = None, format: str = Fmt,
                     user: User = Depends(require("reports.view")), db: Session = Depends(get_db)) -> Any:
    df, dt = _range(date_from, date_to)
    on_hand = dict(db.execute(select(StockBalance.item_id, func.sum(StockBalance.quantity)).group_by(StockBalance.item_id)).all())
    reserved = dict(db.execute(select(StockReservation.item_id, func.sum(StockReservation.quantity))
                               .where(StockReservation.status == "active").group_by(StockReservation.item_id)).all())
    mv = db.execute(select(StockMovement.item_id, StockTransaction.txn_type, func.sum(StockMovement.quantity_change))
                    .join(StockTransaction, StockTransaction.id == StockMovement.transaction_id)
                    .where(StockMovement.occurred_at >= _dt(df), StockMovement.occurred_at < _dt(dt, True))
                    .group_by(StockMovement.item_id, StockTransaction.txn_type)).all()
    moves: dict[uuid.UUID, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for iid, tt, q in mv:
        moves[iid][tt] += q
    data = []
    for item in db.execute(select(Item).where(Item.is_active.is_(True)).order_by(Item.name)).unique().scalars():
        oh, rs = Decimal(on_hand.get(item.id, 0)), Decimal(reserved.get(item.id, 0))
        m = moves[item.id]
        data.append({"sku": item.sku, "name": item.name, "category": item.category.name if item.category else "",
                     "type": item.item_type, "unit": item.unit.name, "in": m["in"], "out": -m["out"],
                     "adjust": m["adjustment"] + m["opname"], "on_hand": oh, "reserved": rs,
                     "available": oh - rs, "min": item.min_stock, "low": oh < item.min_stock})
    report = {"title": "Laporan Inventory", "subtitle": f"Mutasi {df:%d/%m/%Y} – {dt:%d/%m/%Y}; saldo per hari ini",
              "columns": [{"key": k, "label": label} for k, label in [
                  ("sku", "SKU"), ("name", "Barang"), ("category", "Kategori"), ("unit", "Satuan"), ("in", "Masuk"),
                  ("out", "Keluar"), ("adjust", "Penyesuaian"), ("on_hand", "Saldo"), ("reserved", "Reservasi"),
                  ("available", "Tersedia"), ("min", "Stok Min"), ("low", "Kritis")]],
              "rows": data,
              "summary": {"Jumlah barang": len(data), "Stok kritis": sum(1 for d in data if d["low"]),
                          "Aset rusak/perbaikan": db.execute(select(func.count()).select_from(Asset).where(
                              Asset.status.in_(("broken", "maintenance")))).scalar_one()}}
    return _respond(db, user, report, format, "inventory")


@router.get("/tasks")
def tasks_report(date_from: date | None = None, date_to: date | None = None, department_id: uuid.UUID | None = None,
                 format: str = Fmt, user: User = Depends(require("reports.view")), db: Session = Depends(get_db)) -> Any:
    df, dt = _range(date_from, date_to)
    if user.role.data_scope != "all":
        department_id = user.department_id
    now = datetime.now(UTC)
    stmt = (select(User.id, User.full_name, Department.name, StatusDefinition.category, Task.due_at, Task.completed_at)
            .join(task_assignees, task_assignees.c.user_id == User.id).join(Task, Task.id == task_assignees.c.task_id)
            .join(StatusDefinition, StatusDefinition.id == Task.status_id)
            .outerjoin(Department, Department.id == User.department_id)
            .where(Task.created_at >= _dt(df), Task.created_at < _dt(dt, True)))
    if department_id:
        stmt = stmt.where(User.department_id == department_id)
    agg: dict[uuid.UUID, dict[str, Any]] = {}
    for uid, name, dept, cat, due, done_at in db.execute(stmt).all():
        a = agg.setdefault(uid, {"name": name, "department": dept or "", "total": 0, "done": 0, "open": 0,
                                 "overdue": 0, "on_time": 0, "cancelled": 0})
        a["total"] += 1
        if cat == "done":
            a["done"] += 1
            if due is None or (done_at and done_at <= due):
                a["on_time"] += 1
        elif cat == "cancelled":
            a["cancelled"] += 1
        else:
            a["open"] += 1
            if due and due < now:
                a["overdue"] += 1
    data = []
    for a in sorted(agg.values(), key=lambda x: x["name"]):
        a["completion"] = f"{round(100 * a['done'] / a['total'])}%" if a["total"] else "-"
        a["on_time_rate"] = f"{round(100 * a['on_time'] / a['done'])}%" if a["done"] else "-"
        data.append(a)
    report = {"title": "Laporan Tugas per Karyawan", "subtitle": f"Tugas dibuat {df:%d/%m/%Y} – {dt:%d/%m/%Y}",
              "columns": [{"key": k, "label": label} for k, label in [
                  ("name", "Karyawan"), ("department", "Departemen"), ("total", "Total"), ("done", "Selesai"),
                  ("open", "Berjalan"), ("overdue", "Terlambat"), ("cancelled", "Batal"),
                  ("completion", "Penyelesaian"), ("on_time_rate", "Tepat Waktu")]],
              "rows": data,
              "summary": {"Total penugasan": sum(d["total"] for d in data),
                          "Terlambat": sum(d["overdue"] for d in data)}}
    return _respond(db, user, report, format, "tugas")


@router.get("/operations")
def operations_report(date_from: date | None = None, date_to: date | None = None, format: str = Fmt,
                      user: User = Depends(require("reports.view")), db: Session = Depends(get_db)) -> Any:
    df, dt = _range(date_from, date_to)
    issues = (select(OperationalIssue.report_id, func.count().label("n"),
                     func.count().filter(OperationalIssue.status != "resolved").label("open"))
              .group_by(OperationalIssue.report_id).subquery())
    stmt = (select(OperationalReport, Zone.name, User.full_name, issues.c.n, issues.c.open)
            .join(Zone, Zone.id == OperationalReport.zone_id)
            .outerjoin(User, User.id == OperationalReport.created_by)
            .outerjoin(issues, issues.c.report_id == OperationalReport.id)
            .where(OperationalReport.report_date >= df, OperationalReport.report_date <= dt)
            .order_by(OperationalReport.report_date, Zone.name))
    if user.role.data_scope == "zone":
        stmt = stmt.where(OperationalReport.zone_id.in_(user.zone_ids or [uuid.uuid4()]))
    data = [{"date": r.report_date, "zone": z, "shift": r.shift, "condition": r.condition, "visitors": r.visitor_count,
             "staff": r.staff_on_duty, "issues": n or 0, "open_issues": o or 0, "status": r.status, "by": by,
             "summary": r.summary} for r, z, by, n, o in db.execute(stmt).unique().all()]
    report = {"title": "Laporan Operasional", "subtitle": f"Periode {df:%d/%m/%Y} – {dt:%d/%m/%Y}",
              "columns": [{"key": k, "label": label} for k, label in [
                  ("date", "Tanggal"), ("zone", "Zona"), ("shift", "Shift"), ("condition", "Kondisi"),
                  ("visitors", "Pengunjung"), ("staff", "Petugas"), ("issues", "Kendala"),
                  ("open_issues", "Kendala Terbuka"), ("status", "Status"), ("by", "Pelapor"), ("summary", "Ringkasan")]],
              "rows": data,
              "summary": {"Jumlah laporan": len(data), "Total pengunjung": sum(d["visitors"] or 0 for d in data),
                          "Total kendala": sum(d["issues"] for d in data)}}
    return _respond(db, user, report, format, "operasional")


@router.get("/maintenance")
def maintenance_report(date_from: date | None = None, date_to: date | None = None, format: str = Fmt,
                       user: User = Depends(require("reports.view")), db: Session = Depends(get_db)) -> Any:
    df, dt = _range(date_from, date_to)
    tech = User.__table__.alias("tech")
    rows = db.execute(
        select(MaintenanceTicket, Asset.asset_tag, Asset.name, tech.c.full_name)
        .outerjoin(Asset, Asset.id == MaintenanceTicket.asset_id)
        .outerjoin(tech, tech.c.id == MaintenanceTicket.technician_id)
        .where(MaintenanceTicket.reported_at >= _dt(df), MaintenanceTicket.reported_at < _dt(dt, True))
        .order_by(MaintenanceTicket.reported_at)).unique().all()
    data, durations = [], []
    for t, tag, aname, tname in rows:
        hours = None
        if t.resolved_at:
            hours = round((t.resolved_at - t.reported_at).total_seconds() / 3600, 1)
            durations.append(hours)
        data.append({"code": t.code, "reported": t.reported_at, "asset": f"{tag} {aname}" if tag else "-",
                     "title": t.title, "severity": t.severity, "status": t.status, "technician": tname or "-",
                     "hours": hours})
    wo_done = db.execute(select(func.count(), func.coalesce(func.sum(WorkOrder.labor_hours), 0)).where(
        WorkOrder.status == "completed", WorkOrder.completed_at >= _dt(df), WorkOrder.completed_at < _dt(dt, True))).one()
    report = {"title": "Laporan Maintenance", "subtitle": f"Periode {df:%d/%m/%Y} – {dt:%d/%m/%Y}",
              "columns": [{"key": k, "label": label} for k, label in [
                  ("code", "Tiket"), ("reported", "Dilaporkan"), ("asset", "Aset"), ("title", "Masalah"),
                  ("severity", "Tingkat"), ("status", "Status"), ("technician", "Teknisi"),
                  ("hours", "Waktu Penyelesaian (jam)")]],
              "rows": data,
              "summary": {"Jumlah tiket": len(data),
                          "Tiket terbuka": sum(1 for d in data if d["status"] not in ("resolved", "closed", "cancelled")),
                          "Rata-rata waktu penyelesaian (jam)": round(sum(durations) / len(durations), 1) if durations else "-",
                          "Work order selesai": wo_done[0], "Total jam kerja": wo_done[1]}}
    return _respond(db, user, report, format, "maintenance")


@router.get("/employee-activity")
def employee_activity(date_from: date | None = None, date_to: date | None = None, format: str = Fmt,
                      user: User = Depends(require("reports.view", "audit.read")), db: Session = Depends(get_db)) -> Any:
    df, dt = _range(date_from, date_to)
    rng = and_(AuditLog.occurred_at >= _dt(df), AuditLog.occurred_at < _dt(dt, True))
    acts = {uid: (n, last) for uid, n, last in db.execute(
        select(AuditLog.actor_user_id, func.count(), func.max(AuditLog.occurred_at)).where(rng)
        .group_by(AuditLog.actor_user_id)).all()}
    logins = dict(db.execute(select(AuditLog.actor_user_id, func.count()).where(rng, AuditLog.action == "login")
                             .group_by(AuditLog.actor_user_id)).all())
    creates = dict(db.execute(select(AuditLog.actor_user_id, func.count()).where(rng, AuditLog.action == "create")
                              .group_by(AuditLog.actor_user_id)).all())
    updates = dict(db.execute(select(AuditLog.actor_user_id, func.count()).where(rng, AuditLog.action == "update")
                              .group_by(AuditLog.actor_user_id)).all())
    stmt = select(User).order_by(User.full_name)
    if user.role.data_scope != "all":
        stmt = stmt.where(User.department_id == user.department_id)
    data = []
    for u in db.execute(stmt).unique().scalars():
        n, last = acts.get(u.id, (0, None))
        data.append({"code": u.employee_code, "name": u.full_name,
                     "department": u.department.name if u.department else "", "role": u.role.name,
                     "status": u.status, "logins": logins.get(u.id, 0), "creates": creates.get(u.id, 0),
                     "updates": updates.get(u.id, 0), "total": n, "last": last})
    report = {"title": "Laporan Aktivitas Karyawan", "subtitle": f"Periode {df:%d/%m/%Y} – {dt:%d/%m/%Y}",
              "columns": [{"key": k, "label": label} for k, label in [
                  ("code", "NIK"), ("name", "Nama"), ("department", "Departemen"), ("role", "Role"),
                  ("status", "Status"), ("logins", "Login"), ("creates", "Input Baru"), ("updates", "Perubahan"),
                  ("total", "Total Aktivitas"), ("last", "Aktivitas Terakhir")]],
              "rows": data, "summary": {"Karyawan": len(data), "Total aktivitas": sum(d["total"] for d in data)}}
    return _respond(db, user, report, format, "aktivitas-karyawan")
