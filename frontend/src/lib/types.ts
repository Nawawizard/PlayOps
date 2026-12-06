export type UUID = string;
export type Page<T> = { items: T[]; total: number; page: number; size: number };
export type Ref = { id: UUID; name: string };
export type UserRef = { id: UUID; full_name: string; employee_code: string };

export type Me = {
  id: UUID; employee_code: string; full_name: string; email: string; phone: string | null;
  role: { id: UUID; code: string; name: string; data_scope: string };
  department: Ref | null; position: Ref | null; zones: Ref[]; permissions: string[];
  must_change_password: boolean;
};

export type StatusDef = { id: UUID; module: string; code: string; name: string; category: string; color: string;
  sort_order: number; is_default: boolean; is_system: boolean; is_active: boolean };
export type Priority = { id: UUID; code: string; name: string; level: number; color: string; is_active: boolean };
export type MasterItem = { id: UUID; code: string; name: string; is_active: boolean; [k: string]: any };

export type Task = {
  id: UUID; code: string; title: string; description: string | null;
  task_type: Ref | null; priority: { id: UUID; name: string; level: number; color: string } | null;
  status: { id: UUID; code: string; name: string; category: string; color: string };
  department_id: UUID | null; zone_id: UUID | null; event_id: UUID | null; maintenance_ticket_id: UUID | null;
  start_at: string | null; due_at: string | null; completed_at: string | null; progress: number;
  assignees: UserRef[]; watchers: UserRef[]; requires_review: boolean; checklist: { id: UUID; title: string; is_done: boolean; done_at: string | null; done_by: UUID | null; sort_order: number }[];
  is_overdue: boolean; created_at: string; created_by: UUID | null; created_by_name: string | null; updated_at: string; updated_by: UUID | null;
};

export type EventT = {
  id: UUID; code: string; name: string; event_type: Ref | null; event_type_id: UUID | null; description: string | null;
  zone_id: UUID | null; department_id: UUID | null; venue: string | null; start_at: string; end_at: string; status: string;
  pic: UserRef | null; pic_user_id: UUID | null; expected_visitors: number | null; budget_approved: boolean;
  cancel_reason: string | null; created_at: string; created_by: UUID | null; updated_at: string; updated_by: UUID | null;
  reviewed_by: UUID | null; reviewed_at: string | null; review_note: string | null; archived_at: string | null;
  can_manage: boolean; pending_approval: string | null;
};
