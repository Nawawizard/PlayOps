# ERD — PlayOps

49 tabel aplikasi plus `alembic_version`. Sumber kebenaran skema adalah
`backend/app/models/*` dan migrasi di `backend/alembic/versions/`. CI memastikan keduanya
sinkron dengan `alembic check`.

**Konvensi untuk semua tabel entitas** (tidak diulang di diagram):

- PK `id uuid`.
- `created_at`, `created_by → users.id`, `updated_at`, `updated_by → users.id`. Nilainya
  diisi server dari user yang login.
- Tabel master memiliki `code` unik, `name` dan `is_active`. Data master tidak dihapus jika
  sudah dipakai; data dinonaktifkan agar histori tetap utuh.
- Tabel polimorfik (`comments`, `attachments`, `notifications`, `audit_logs`,
  `approval_requests`) merujuk entitas lewat pasangan `entity_type` + `entity_id`.

## 1. Organisasi, akses dan audit

```mermaid
erDiagram
  departments ||--o{ positions : has
  departments ||--o{ users : employs
  positions   ||--o{ users : holds
  roles       ||--o{ users : grants
  roles       ||--o{ role_permissions : ""
  permissions ||--o{ role_permissions : ""
  users       ||--o{ user_zones : ""
  zones       ||--o{ user_zones : ""
  users       ||--o{ user_sessions : "login sessions"
  users       |o--o| departments : "head_user_id"
  users       |o--o| zones : "supervisor_user_id"
  users       ||--o{ audit_logs : "actor_user_id"
  users       ||--o{ approval_requests : "requested_by / decided_by"
  users       ||--o{ notifications : receives
  departments |o--o{ announcements : audience
  zones       |o--o{ announcements : audience

  users { string employee_code UK; string full_name; string email UK; string password_hash; string status; bool must_change_password; int failed_login_count; timestamptz locked_until }
  roles { string code UK; string name; string data_scope "all|department|zone|own"; bool is_system }
  permissions { string code UK; string module; string description }
  user_sessions { string refresh_token_hash UK; timestamptz expires_at; timestamptz revoked_at; string ip_address }
  audit_logs { string action; string entity_type; string entity_id; jsonb before_json; jsonb after_json; text reason; string approval_status; string request_id; timestamptz occurred_at }
  approval_requests { string request_type; string entity_type; uuid entity_id; jsonb payload; string status; timestamptz decided_at; text decision_note }
```

`audit_logs` bersifat **append-only** (trigger DB menolak UPDATE, DELETE dan TRUNCATE).

## 2. Master data

```mermaid
erDiagram
  item_categories ||--o{ items : classifies
  units ||--o{ items : measures
  zones ||--o{ storage_locations : contains
  event_types ||--o{ events : types
  task_types ||--o{ tasks : types
  priorities ||--o{ tasks : prioritises
  priorities ||--o{ maintenance_tickets : prioritises
  status_definitions ||--o{ tasks : "status_id"
  status_definitions { string module; string code; string name; string category "open|in_progress|on_hold|done|cancelled"; string color; bool is_default; bool is_system }
  priorities { string code UK; string name; int level; string color }
  document_counters { string prefix PK; int year PK; int last_value }
```

`document_counters` menghasilkan nomor dokumen seperti `TSK-2026-0001`, `EVT-…`, `GRN-…`,
`GIS-…`, `TRF-…`, `ADJ-…`, `OPN-…`, `MNT-…` dan `WO-…`.

## 3. Tugas dan event

```mermaid
erDiagram
  tasks ||--o{ task_assignees : ""
  users ||--o{ task_assignees : ""
  tasks ||--o{ task_watchers : "shared with"
  users ||--o{ task_watchers : ""
  tasks ||--o{ task_checklist_items : has
  tasks ||--o{ task_status_history : logs
  events |o--o{ tasks : "event_id"
  maintenance_tickets |o--o{ tasks : "maintenance_ticket_id"
  departments |o--o{ tasks : scope
  zones |o--o{ tasks : scope

  events ||--o{ event_team_members : team
  users ||--o{ event_team_members : ""
  events ||--o{ event_budget_items : budget
  events ||--o{ event_inventory_requirements : needs
  items ||--o{ event_inventory_requirements : ""
  events ||--o{ event_checklist_items : checklist
  events ||--o| event_evaluations : evaluation
  events ||--o{ event_status_history : logs
  users |o--o{ events : "pic_user_id"

  tasks { string code UK; string title; timestamptz due_at; int progress; timestamptz completed_at; bool requires_review }
  events { string code UK; string name; string status "draft..completed|cancelled"; timestamptz start_at; timestamptz end_at; bool budget_approved; text cancel_reason; uuid reviewed_by; text review_note; timestamptz archived_at }
  event_budget_items { string category; numeric planned_amount; numeric actual_amount }
  event_checklist_items { string phase "preparation|execution|closing"; bool is_done }
```

## 4. Inventory

```mermaid
erDiagram
  items ||--o{ stock_balances : ""
  storage_locations ||--o{ stock_balances : ""
  stock_transactions ||--|{ stock_transaction_lines : lines
  items ||--o{ stock_transaction_lines : ""
  stock_transactions ||--o{ stock_movements : "posted ledger"
  stock_transaction_lines ||--o{ stock_movements : ""
  items ||--o{ stock_reservations : ""
  events ||--o{ stock_reservations : reserves
  events |o--o{ stock_transactions : "event_id"
  work_orders |o--o{ stock_transactions : "work_order_id"
  stock_opnames |o--o{ stock_transactions : "opname_id"
  stock_opnames ||--|{ stock_opname_lines : counts
  items ||--o{ assets : "item_id (asset type)"
  storage_locations |o--o{ assets : location
  zones |o--o{ assets : zone

  stock_balances { uuid item_id PK; uuid location_id PK; numeric quantity }
  stock_transactions { string code UK; string txn_type "in|out|transfer|adjustment|opname"; string status "draft|pending_approval|posted|rejected|cancelled"; timestamptz posted_at }
  stock_movements { numeric quantity_change; numeric balance_after; timestamptz occurred_at }
  stock_reservations { numeric quantity; string status "active|consumed|released" }
  assets { string asset_tag UK; string name; string status "operational|maintenance|broken|retired" }
```

`stock_movements` bersifat append-only. `stock_balances` hanya dapat diubah oleh fungsi
posting (dijaga trigger `playops_stock_balance_guard`).

## 5. Operasional dan maintenance

```mermaid
erDiagram
  zones ||--o{ operational_reports : "per date+shift (unique)"
  operational_reports ||--o{ operational_issues : issues
  operational_issues |o--o| maintenance_tickets : escalated
  operational_issues |o--o| tasks : "follow-up task"
  departments |o--o{ operational_reports : ""
  users |o--o{ assets : custodian
  assets |o--o{ maintenance_tickets : "damage reports"
  maintenance_tickets |o--o{ work_orders : "corrective"
  maintenance_schedules |o--o{ work_orders : "preventive"
  assets ||--o{ maintenance_schedules : ""
  work_orders ||--o{ work_order_materials : uses
  items ||--o{ work_order_materials : ""
  stock_transactions |o--o{ work_order_materials : "issued by"
  users |o--o{ work_orders : technician
  users |o--o{ maintenance_tickets : technician

  operational_reports { date report_date; string shift; string condition; int visitor_count; string status "draft|submitted|reviewed"; bool follow_up_required }
  maintenance_tickets { string code UK; string severity; string status "open..verified..closed|cancelled"; text resolution; uuid verified_by; timestamptz verified_at; bool asset_out_of_service }
  work_orders { string code UK; string wo_type "corrective|preventive"; string status; numeric labor_hours; text actions_taken }
  maintenance_schedules { int frequency_days; date next_due_date; date last_done_date }
```

## 6. Kolaborasi (polimorfik)

```mermaid
erDiagram
  comments |o--o{ comments : "parent_id (reply)"
  comments { string entity_type; uuid entity_id; text body; bool is_deleted }
  attachments { string entity_type; uuid entity_id; string file_name; string content_type; int size_bytes; string storage_key }
  notifications { uuid user_id; string type; string title; string link; timestamptz read_at }
```

Nilai `entity_type` yang dipakai: `task`, `event`, `maintenance_ticket`, `work_order` dan
`operational_report`.
