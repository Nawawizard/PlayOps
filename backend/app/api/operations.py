import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models.operations import OperationalIssue, OperationalReport
from app.models.org import User, Zone
from app.schemas.common import Page
from app.schemas.ops import (
    IssueIn,
    IssueOut,
    IssueTaskIn,
    IssueUpdate,
    ReportIn,
    ReportOut,
    ReportUpdate,
    ReviewIn,
    TicketOut,
)
from app.services import access
from app.services.maintenance import create_ticket, ticket_out
from app.services.notifications import notify, users_with_permission
from app.services.tasks import create_task

router = APIRouter(prefix="/operations", tags=["operations"])


def out(db: Session, r: OperationalReport) -> ReportOut:
    zone = db.get(Zone, r.zone_id)
    name = db.execute(select(User.full_name).where(User.id == r.created_by)).scalar_one_or_none() if r.created_by else None
    return ReportOut.model_validate(r).model_copy(update={"zone_name": zone.name if zone else None, "created_by_name": name})


def _get(db: Session, user: User, report_id: uuid.UUID) -> OperationalReport:
    if "operations.read" not in user.permission_codes:
        raise forbidden()
    r = db.execute(select(OperationalReport).where(OperationalReport.id == report_id, access.report_filter(user))).unique().scalar_one_or_none()
    if r is None:
        raise not_found("Laporan operasional")
    return r


def _can_review(user: User, r: OperationalReport) -> bool:
    if "operations.review" not in user.permission_codes or r.created_by == user.id:
        return False
    s = user.role.data_scope
    return s in ("all", "department") or r.zone_id in user.zone_ids


@router.get("/reports", response_model=Page[ReportOut])
def list_reports(date_from: date | None = None, date_to: date | None = None, zone_id: uuid.UUID | None = None,
                 status: str | None = None, condition: str | None = None, params: PageParams = Depends(),
                 user: User = Depends(require("operations.read")), db: Session = Depends(get_db)) -> dict:
    stmt = select(OperationalReport).where(access.report_filter(user)).order_by(
        OperationalReport.report_date.desc(), OperationalReport.created_at.desc())
    if date_from:
        stmt = stmt.where(OperationalReport.report_date >= date_from)
    if date_to:
        stmt = stmt.where(OperationalReport.report_date <= date_to)
    if zone_id:
        stmt = stmt.where(OperationalReport.zone_id == zone_id)
    if status:
        stmt = stmt.where(OperationalReport.status == status)
    if condition:
        stmt = stmt.where(OperationalReport.condition == condition)
    return paginate(db, stmt, params, transform=lambda r: out(db, r))


@router.post("/reports", response_model=ReportOut, status_code=201)
def create_report(body: ReportIn, user: User = Depends(require("operations.create")), db: Session = Depends(get_db)) -> ReportOut:
    if user.role.data_scope not in ("all", "department") and body.zone_id not in user.zone_ids:
        raise forbidden("Anda hanya dapat membuat laporan untuk zona tugas Anda")
    if body.report_date > date.today():
        raise bad_request("Tanggal laporan tidak boleh di masa depan")
    r = OperationalReport(id=uuid.uuid4(), **body.model_dump(exclude={"issues"}), status="draft")
    r.issues = [OperationalIssue(id=uuid.uuid4(), **i.model_dump()) for i in body.issues]
    db.add(r)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Laporan untuk zona, tanggal dan shift tersebut sudah ada") from exc
    return out(db, r)


@router.get("/reports/{report_id}", response_model=ReportOut)
def get_report(report_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ReportOut:
    return out(db, _get(db, user, report_id))


@router.patch("/reports/{report_id}", response_model=ReportOut)
def update_report(report_id: uuid.UUID, body: ReportUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> ReportOut:
    r = _get(db, user, report_id)
    if r.created_by != user.id:
        raise forbidden("Hanya pembuat laporan yang dapat mengubahnya")
    if r.status != "draft":
        raise bad_request("Laporan yang sudah dikirim tidak dapat diubah")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(r, k, v)
    db.commit()
    return out(db, r)


@router.post("/reports/{report_id}/submit", response_model=ReportOut)
def submit(report_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ReportOut:
    r = _get(db, user, report_id)
    if r.created_by != user.id or r.status != "draft":
        raise bad_request("Laporan tidak dapat dikirim")
    r.status = "submitted"
    r.submitted_at = datetime.now(UTC)
    zone = db.get(Zone, r.zone_id)
    reviewers = [uid for uid in users_with_permission(db, "operations.review")
                 if _can_review(db.get(User, uid), r)]
    notify(db, reviewers, "ops_report_submitted", f"Laporan operasional {zone.name if zone else ''} {r.report_date:%d/%m}",
           body=r.summary[:200], link=f"/operations/{r.id}", entity_type="operational_report", entity_id=r.id,
           exclude=user.id)
    db.commit()
    return out(db, r)


@router.post("/reports/{report_id}/review", response_model=ReportOut)
def review(report_id: uuid.UUID, body: ReviewIn, user: User = Depends(require("operations.review")),
           db: Session = Depends(get_db)) -> ReportOut:
    r = _get(db, user, report_id)
    if not _can_review(user, r):
        raise forbidden("Anda tidak dapat meninjau laporan ini")
    if r.status != "submitted":
        raise bad_request("Hanya laporan yang sudah dikirim yang dapat ditinjau")
    r.status, r.reviewed_by, r.reviewed_at, r.review_note = "reviewed", user.id, datetime.now(UTC), body.note
    notify(db, [r.created_by], "ops_report_reviewed", f"Laporan {r.report_date:%d/%m} telah ditinjau", body=body.note,
           link=f"/operations/{r.id}", entity_type="operational_report", entity_id=r.id)
    db.commit()
    return out(db, r)


# ---- issues (kendala & tindak lanjut) -----------------------------------------------

@router.get("/issues", response_model=list[IssueOut])
def open_issues(status: str | None = "open", user: User = Depends(require("operations.read")),
                db: Session = Depends(get_db)) -> list:
    stmt = (select(OperationalIssue).join(OperationalReport, OperationalReport.id == OperationalIssue.report_id)
            .where(access.report_filter(user)).order_by(OperationalIssue.created_at.desc()).limit(200))
    if status:
        stmt = stmt.where(OperationalIssue.status.in_(status.split(",")))
    return list(db.execute(stmt).unique().scalars())


@router.post("/reports/{report_id}/issues", response_model=IssueOut, status_code=201)
def add_issue(report_id: uuid.UUID, body: IssueIn, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> OperationalIssue:
    r = _get(db, user, report_id)
    if r.created_by != user.id and not _can_review(user, r):
        raise forbidden()
    i = OperationalIssue(id=uuid.uuid4(), report_id=r.id, **body.model_dump())
    db.add(i)
    if body.follow_up_user_id:
        notify(db, [body.follow_up_user_id], "ops_follow_up", "Tindak lanjut kendala operasional",
               body=body.description[:200], link=f"/operations/{r.id}", entity_type="operational_report",
               entity_id=r.id, exclude=user.id)
    db.commit()
    return i


@router.patch("/issues/{issue_id}", response_model=IssueOut)
def update_issue(issue_id: uuid.UUID, body: IssueUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> OperationalIssue:
    i = db.get(OperationalIssue, issue_id)
    if i is None:
        raise not_found("Kendala")
    r = _get(db, user, i.report_id)
    if user.id not in (r.created_by, i.follow_up_user_id) and not _can_review(user, r):
        raise forbidden()
    data = body.model_dump(exclude_unset=True)
    if data.get("status") == "resolved" and i.status != "resolved":
        i.resolved_at = datetime.now(UTC)
    for k, v in data.items():
        setattr(i, k, v)
    db.commit()
    return i


@router.post("/issues/{issue_id}/escalate", response_model=TicketOut)
def escalate(issue_id: uuid.UUID, user: User = Depends(require("maintenance.report")),
             db: Session = Depends(get_db)) -> TicketOut:
    """Turn an operational issue into a maintenance ticket (laporan kerusakan)."""
    i = db.get(OperationalIssue, issue_id)
    if i is None:
        raise not_found("Kendala")
    r = _get(db, user, i.report_id)
    if i.maintenance_ticket_id:
        raise bad_request("Kendala sudah diteruskan ke maintenance")
    t = create_ticket(db, title=f"Kendala operasional {r.report_date:%d/%m}", description=i.description,
                      zone_id=r.zone_id, severity=i.severity)
    i.maintenance_ticket_id = t.id
    i.status = "in_progress"
    db.commit()
    return ticket_out(db, t)


@router.post("/issues/{issue_id}/task", response_model=IssueOut)
def issue_to_task(issue_id: uuid.UUID, body: IssueTaskIn, user: User = Depends(require("task.create")),
                  db: Session = Depends(get_db)) -> OperationalIssue:
    """Blueprint §5.4: a follow-up on an operational issue can become a task, linked back to the issue."""
    i = db.get(OperationalIssue, issue_id)
    if i is None:
        raise not_found("Kendala")
    r = _get(db, user, i.report_id)
    if user.id not in (r.created_by, i.follow_up_user_id) and not _can_review(user, r):
        raise forbidden()
    if i.task_id:
        raise bad_request("Kendala sudah dibuatkan tugas")
    assignees = body.assignee_ids or ([i.follow_up_user_id] if i.follow_up_user_id else [])
    t = create_task(db, title=body.title or f"Tindak lanjut kendala {r.report_date:%d/%m}: {i.description[:120]}",
                    description=(i.follow_up_action or i.description), assignee_ids=assignees, zone_id=r.zone_id,
                    department_id=r.department_id, due_at=body.due_at, priority_id=body.priority_id)
    i.task_id = t.id
    if i.status == "open":
        i.status = "in_progress"
    db.commit()
    return i
