# Gestion des absences RFID (M1) Implementation Plan

> **For agentic workers:** executed natively in one session (user goal: "build until the end, without deploying"). Steps use checkboxes.

**Goal:** Django app that records RFID attendance, computes absences per student/subject, alerts at the threshold, handles justifications, teacher hours, dashboard and exports.

**Architecture:** One Django project (`config`) with apps `core` (settings, notifications, audit), `accounts` (user+role, cards), `academics` (groups, subjects, rooms, readers, timetable slots, sessions), `attendance` (scans, attendance, services), `justifications`, `reports`. All business rules live in `attendance/services.py` and are called by thin views and the reader API.

**Tech Stack:** Python 3.14, Django 6, SQLite by default / PostgreSQL via `DATABASE_URL`, openpyxl, reportlab, Django test runner, coverage.

**Spec:** `docs/superpowers/specs/2026-12-03-gestion-absences-design.md`

## Global Constraints

- Interface in French, timezone `Africa/Algiers`.
- Alert threshold default 3, counts ALL absences (justified or not), fires once per (student, subject) until the count drops below the threshold.
- Late cutoff 15 min, session-open tolerance 15 min, justification deadline 7 days, files PDF/JPG/PNG max 5 MB, a refused justification can be resubmitted once.
- Reader is online-only, server clock, one token per reader bound to a room; reader sends only the card UID.
- Hours count only `closed` sessions; cancelled/missed never count.
- Every absence status change is audited (who, when, old, new, reason).

## Review Focus

- Same card scanned twice in one session -> `duplicate`, no second row.
- Student scans before the teacher opened the session -> refused `session_not_open`, logged.
- Deactivated or unknown card -> refused and logged, never crashes.
- Two back-to-back sessions in the same room -> scan attaches to the one containing "now".
- Manual correction that lowers the count under the threshold -> alert can fire again.

---

### Task 1: Project, core models, settings
**Files:** `manage.py`, `config/*`, `core/models.py` (`Setting`, `Notification`, `AuditLog`, `AlertSent`), `core/settings_store.py`, `core/tests/`.
**Produces:** `get_setting(key) -> int`, `notify(user, title, body)`, `audit(actor, action, target, old, new, reason)`.
- [ ] Test defaults and override of `get_setting`; implement; run `manage.py test core`.

### Task 2: Accounts and academics
**Files:** `accounts/models.py` (`User.role`, `Card`), `academics/models.py` (`Group`, `StudentProfile`, `Subject`, `Room`, `Reader`, `Slot`, `Session`), admin registrations, CSV import service `academics/importer.py`.
**Produces:** `Session.status` in `scheduled|open|closed|cancelled|missed`; `generate_sessions(date_from, date_to)`.
- [ ] Tests: generation is idempotent, skips existing; CSV import creates students/cards and reports bad rows.

### Task 3: Attendance engine
**Files:** `attendance/models.py` (`Scan`, `Attendance`), `attendance/services.py`, `attendance/api.py`.
**Produces:** `process_scan(token, uid, now) -> ScanResult(code, ok, message)`, `close_session(session, by, now)`, `cancel_session`, `correct_attendance(att, status, by, reason)`, `close_due_sessions(now)`, `student_stats(student)`.
- [ ] Tests for each Review Focus item, late flag, close marking absentees, alert once + re-arm.

### Task 4: Justifications
**Files:** `justifications/models.py`, `services.py`.
**Produces:** `submit(student, attendance_ids, reason, file)`, `decide(justification, admin, accept, observation)`.
- [ ] Tests: deadline, file type/size, resubmit once, accept sets absences `justified`, audit rows.

### Task 5: Web interfaces
**Files:** `accounts/views.py`, `attendance/views.py`, `justifications/views.py`, `templates/**`, `static/css/app.css`.
- [ ] Role-protected views for student, teacher, admin; tests for access control and key flows.

### Task 6: Reports and exports
**Files:** `reports/services.py` (hours, dashboard stats), `reports/views.py`, exports (xlsx, pdf).
- [ ] Tests for hours (closed only, planned vs done) and export responses.

### Task 7: Reader simulator, README, verification
**Files:** `scripts/simulate_reader.py`, admin simulator page, `README.md`, demo data command `seed_demo`.
- [ ] Run full suite with coverage, manual smoke test via browser, security checks.
