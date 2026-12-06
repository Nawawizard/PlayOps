"""Import every model so Base.metadata is complete (Alembic autogenerate, tests)."""

from app.models.audit import ApprovalRequest, AuditLog
from app.models.base import Base
from app.models.common import Announcement, Attachment, Comment, DocumentCounter, Notification
from app.models.event import (
    Event,
    EventBudgetItem,
    EventChecklistItem,
    EventEvaluation,
    EventInventoryRequirement,
    EventStatusHistory,
    EventTeamMember,
)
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
from app.models.maintenance import MaintenanceSchedule, MaintenanceTicket, WorkOrder, WorkOrderMaterial
from app.models.master import (
    EventType,
    ItemCategory,
    Priority,
    StatusDefinition,
    StorageLocation,
    TaskType,
    Unit,
)
from app.models.operations import OperationalIssue, OperationalReport
from app.models.org import Department, Permission, Position, Role, User, UserSession, Zone
from app.models.task import Task, TaskChecklistItem, TaskStatusHistory

__all__ = [
    "Announcement", "ApprovalRequest", "Asset", "Attachment", "AuditLog", "Base", "Comment", "Department",
    "DocumentCounter", "Event", "EventBudgetItem", "EventChecklistItem", "EventEvaluation",
    "EventInventoryRequirement", "EventStatusHistory", "EventTeamMember", "EventType", "Item", "ItemCategory",
    "MaintenanceSchedule", "MaintenanceTicket", "Notification", "OperationalIssue", "OperationalReport",
    "Permission", "Position", "Priority", "Role", "StatusDefinition", "StockBalance", "StockMovement",
    "StockOpname", "StockOpnameLine", "StockReservation", "StockTransaction", "StockTransactionLine",
    "StorageLocation", "Task", "TaskChecklistItem", "TaskStatusHistory", "TaskType", "Unit", "User",
    "UserSession", "WorkOrder", "WorkOrderMaterial", "Zone",
]
