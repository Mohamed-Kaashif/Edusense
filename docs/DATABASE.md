# DATABASE.md — Target PostgreSQL Schema

Source of truth: **FINAL FROZEN PRD v5.0 §27–§30**. This documents the target schema — nothing
is created yet (Phase 1 of `IMPLEMENTATION_PLAN.md`). No table listed here is invented beyond
what the PRD specifies; the PRD explicitly lists tables that must **not** exist (see §12 below).

Legacy Excel/CSV data must be mapped into these normalized entities during Phase 1 migration —
see `IMPLEMENTATION_PLAN.md` and PRD §50.

---

## 0. Design Principles (cross-ref `BRAIN.md` §8, PRD §27)

- PostgreSQL is the only database; pgvector extension for embeddings — no separate vector DB.
- Derived values (CGPA, `attendance_rate`, `assignments_submitted`, `past_failures`, age) are
  **never** stored as static columns — computed at query time.
- Historical records preserved: soft-delete, append-only corrections, deactivated (not deleted)
  embeddings.
- `UNIQUE(timetable_id, date)` on `Attendance_Session` enforces the session state machine at the
  DB level.
- Every biometric operation logged to `audit_log`, including reads.
- One attendance table architecture — `Attendance_Session` + `Attendance_Record` only.
- No table added without a distinct, non-duplicative responsibility.

---

## 1. `users`

**Purpose:** Single authentication surface for all user types.
**PK:** `id` (SERIAL)
**Key constraints:** `email` UNIQUE NOT NULL; `role` ENUM (`student`,`faculty`,`hod`,`principal`)
NOT NULL; `is_active` soft-delete flag.
**Relationships:** 1:1 → `Master_Student` / `Master_Faculty` (via `user_id`); 1:N →
`chatbot_conversations`, `audit_log`, `warnings`.
**Historical requirement:** `is_active = FALSE` disables login without deleting the row.
**Audit:** role changes logged to `audit_log`.

## 2. `Master_Student`

**Purpose:** Student academic identity/profile; static/slowly-changing data only.
**PK:** `usn` (VARCHAR(20))
**Key FKs:** `user_id` → `users.id` (UNIQUE NOT NULL)
**Key constraints:** `enrollment_status` ENUM (`pending_biometric`,`enrolled`,`inactive`,
`graduated`); `consent_given_at` nullable — **must be non-null before any biometric capture**
(consent gate, §7.1, §43); `partial_face_covering_policy_flag` (v5.0 addition, §9.4) —
surfaces a PV note only, never auto-identifies.
**Not stored here (query-time only):** `attendance_rate`, CGPA, `assignments_submitted`,
`past_failures`, age (derive from `date_of_birth`).
**Relationships:** 1:N → `section_enrollments`, `Students_Encoding`, `seat_grid_history`,
`Attendance_Record`, `assignment_submissions`, `marks`, `projects`; 1:1 →
`student_profile_survey`.
**Audit:** biometric-related reads/writes on this student's data are logged.

## 3. `Master_Faculty`

**Purpose:** Faculty identity/role. HOD/Principal are `users.role` values, not separate tables.
**PK:** `faculty_id` (SERIAL)
**Key FKs:** `user_id` → `users.id` (UNIQUE NOT NULL)
**Key constraints:** `is_class_teacher` BOOLEAN (section-scoped privilege flag, not a 5th
role); `is_active` soft-delete.
**Historical requirement:** Faculty identity **remains attached** to historical attendance
sessions, marks, assignments, academic records even after deactivation [§34.1, FROZEN].
**Relationships:** 1:N → `faculty_subject_assignments`, `class_swap`.

## 4. `academic_years`

**PK:** `id`. Constraint: at most one row with `is_current = TRUE` (partial unique index).
**Relationships:** 1:N → `semesters`, `holidays`.

## 5. `semesters`

**PK:** `id`. **FK:** `academic_year_id` → `academic_years.id`.
Constraint: partial unique index on `is_current = TRUE` per `academic_year_id`.
**Relationships:** 1:N → `Class_Section`, `Timetable`, `examinations`, `projects`.

## 6. `departments`

**PK:** `id`. Constraint: `code` UNIQUE NOT NULL.
**FK:** `hod_faculty_id` → `Master_Faculty.faculty_id` (nullable, current HOD).
**Relationships:** 1:N → `subjects`, `Class_Section` (via department_id).

## 7. `subjects`

**PK:** `id`. Constraint: `code` UNIQUE NOT NULL.
**FK:** `department_id` → `departments.id`.

## 8. `classrooms`

**Purpose:** Physical classroom + CCTV camera config. **[EXTENDED — v5.0]**: added
`camera_name`, `camera_status`, `grid_rows`, `grid_cols` to fully support §10.2/§22.1 without
hard-coding.
**PK:** `id`.
**Key fields:** `cctv_rtsp_url` (encrypted, nullable), `cctv_resolution`, `camera_status` ENUM
(`active`,`inactive`,`testing` — administrative state, distinct from live
`camera_health.status`), `grid_rows`/`grid_cols` (default 3x3, §22.1).
**Relationships:** 1:1 → `camera_health`; 1:N → `Timetable`, `Attendance_Session`,
`seat_grid_history`; referenced by `Class_Section.classroom_id`.
**Invariant:** Room numbers and camera stream URLs are **entirely database-driven** — never
hard-coded in the attendance engine [§10.2, NG13].

## 9. `Class_Section`

**PK:** `id`. **Constraint:** `UNIQUE(semester_id, department_id, year_of_study,
section_label)`.
**Key FKs:** `semester_id`, `department_id`, `class_teacher_id` →
`Master_Faculty.faculty_id` (nullable), `classroom_id` → `classrooms.id` (nullable, v5.0
addition — current allocation; historical allocation tracked via `Timetable`, not overwritten
here).
**Relationships:** 1:N → `section_enrollments`, `Timetable`, `faculty_subject_assignments`,
`assignments`, `examinations`.

## 10. `section_enrollments`

**Purpose:** Time-scoped many-to-many between students and sections; preserves historical
section context on transfer.
**PK:** `id`. **FKs:** `usn` → `Master_Student.usn`, `section_id` → `Class_Section.id`.
**Constraint:** partial unique index on `(usn) WHERE valid_to IS NULL` — only one active
enrollment per student.
**Historical requirement:** Section transfer records an effective date (`valid_from`/
`valid_to`); historical membership remains queryable; historical attendance retains the
original section context; historical records are never corrupted/overwritten [§7.1, §34.2,
§40b, FROZEN].

## 11. `faculty_subject_assignments`

**PK:** `id`. **Constraint:** `UNIQUE(faculty_id, subject_id, section_id, semester_id)`.
**FKs:** `faculty_id`, `subject_id`, `section_id`, `semester_id`.
**Historical requirement:** Faculty identity stays attached to historical assignments even if
faculty later becomes inactive.

## 12. `Timetable`

**Purpose:** Schedule definition; the input to the attendance scheduler and the Camera → Room
resolution chain (§10.2, §24).
**PK:** `id`. **Constraint:** `UNIQUE(semester_id, section_id, day_of_week, period_number)`.
**FKs:** `semester_id`, `section_id`, `subject_id`, `faculty_id`, `classroom_id`.
**Historical requirement:** Editing today's timetable **never** rewrites historical
`Attendance_Session` rows — the session's FK preserves the original faculty/subject/classroom
assignment at time of creation [§24.3, FROZEN].
**Relationships:** 1:N → `Attendance_Session`, `class_swap`.

## 13. `class_swap`

**Purpose:** Temporary substitution that does **not** modify the master `Timetable`.
**PK:** `id`. **Constraint:** `UNIQUE(timetable_id, swap_date)`.
**FKs:** `timetable_id`, `original_faculty_id`, `substitute_faculty_id`, `requested_by`,
`approved_by` (all → `Master_Faculty`/`Timetable`).
**Status ENUM:** `requested`,`approved`,`rejected`,`completed`.
**Behavior:** On `swap_date`, scheduler checks `class_swap` before creating
`Attendance_Session`; if approved, session's `substitute_faculty_id` is set while `faculty_id`
retains the original assignment [§25].

## 14. `holidays`

**PK:** `id`. Constraint: `date` UNIQUE NOT NULL. **FK:** `academic_year_id`.
`affects_attendance` BOOLEAN — some holidays don't cancel classes.

## 15. `model_versions`

**Purpose:** Tracks face recognition model versions. **Must exist and be populated before any
`Students_Encoding` row is inserted** [FROZEN].
**PK:** `id`. Key fields: `embedding_dimensions`, `geometry_dimensions`, `model_file_hash`,
`notes` (includes representative-embedding method, alpha/beta/gamma calibration notes).
**Relationships:** 1:N → `Students_Encoding`, `enrollment_sessions`.

## 16. `enrollment_sessions`

**Purpose:** One row per enrollment attempt (initial or re-enrollment).
**PK:** `id`. **FK:** `usn` → `Master_Student.usn`, `model_version_id`.
**Status ENUM:** `pending`,`processing`,`completed`,`failed`,`rejected` +
`rejection_reason` (human-readable).
**Relationships:** 1:N → `Students_Encoding` (via `enrollment_session_id`).
**Cardinality:** multiple rows per student (initial + re-enrollments).

## 17. `Students_Encoding`

**Purpose:** Face embedding gallery + facial geometry — the biometric template store used by
CCTV recognition. **The most sensitive table in the schema.**
**PK:** `id`. **FKs:** `usn`, `enrollment_session_id`, `model_version_id`.
**Key fields:** `embedding vector(512)` (pgvector, primary signal), `geometry_features
vector(N)` (nullable, secondary signal), `pose_label` ENUM (`front`,`left`,`right`,`up`,
`down`,`other`,`representative`), `is_representative` BOOLEAN (16th aggregate row),
`quality_score`, `is_active` (FALSE for superseded re-enrollments).
**Cardinality:** ~16 active rows per student per active enrollment (15 individual + 1
representative).
**Primary index:** `(usn, is_active, model_version_id)`.
**Invariants [FROZEN, §51.1]:**
- Old embeddings set `is_active = FALSE` on re-enrollment — **never deleted**.
- This table is **never mutated** by attendance-observation or Pending-Verification flows; it
  is writable only by the enrollment pipeline (§7.3) and re-enrollment flow (§7.6).
**Audit:** every read is logged (`audit_log`, `action='read_embedding'`).

## 18. `camera_health`

**Purpose:** Proactive CCTV failure detection.
**PK:** `id`. **FK:** `classroom_id` → `classrooms.id` (UNIQUE NOT NULL — one record per
classroom).
**Key fields:** `last_heartbeat`, `status` ENUM (`online`,`offline`,`degraded`),
`failure_detected_at`.
**Index:** `(status) WHERE status != 'online'`.

## 19. `Attendance_Session`

**Purpose:** One row per scheduled class occurrence.
**PK:** `id`. **Critical constraint:** `UNIQUE(timetable_id, date)` — prevents duplicate
sessions on scheduler restart [FROZEN].
**FKs:** `timetable_id`, `section_id`/`subject_id` (denormalized for query efficiency),
`faculty_id` (originally assigned), `substitute_faculty_id` (nullable, set if `class_swap`
applied), `classroom_id`.
**Key fields (v5.0 additions):** `attendance_window_total_minutes` (default 10),
`intensive_observation_minutes` (default 2) — institution-configurable, never hardcoded in
application logic.
**Status ENUM:** `scheduled`,`active`,`finalized`,`cancelled`.
**Indexes:** `(date, section_id)`, `(date, classroom_id)`, `(faculty_id, date)`,
`(status) WHERE status IN ('scheduled','active')`.

## 20. `Attendance_Record`

**Purpose:** One row per student per session. **Never overwritten after finalization** —
corrections go to `attendance_corrections`.
**PK:** `id`. **Constraint:** `UNIQUE(session_id, usn)`.
**FKs:** `session_id`, `usn`.
**Status ENUM:** `present`,`absent`,`pending_verification`,`unresolved` (default
`pending_verification`).
**Key fields:** `confidence_score`, `evidence_frame_count`, `is_manual_override`,
`finalized_at`.
**Invariant [FROZEN]:** Created for **all** enrolled students when the session becomes
`ACTIVE`; updated by the AI engine during the session; locked at finalization.
**Indexes:** `(usn)`, `(session_id, status)`, `(session_id)`.

## 21. `attendance_corrections`

**Purpose:** Append-only correction log. **Never overwritten.**
**PK:** `id`. **FKs:** `record_id` → `Attendance_Record.id`, `corrected_by` → `users.id`.
**Key fields:** `old_status`, `new_status`, `reason` (NOT NULL — forces justification),
`corrected_at`.
**Display rule:** the effective displayed status is the most recent correction's `new_status`
if any exist, else `Attendance_Record.status` (logic in a view or query layer, not by mutating
the base record).

## 22. `pending_verification_reviews`

**Purpose:** Audit trail for the most human-judgment-sensitive step in the system.
**PK:** `id`. **FKs:** `session_id`, `resolved_usn` (nullable), `reviewed_by` → `users.id`.
**Key fields:** `face_crops_shown TEXT[]`, `candidate_scores JSONB`, `grid_context_shown JSONB`
(nullable, v5.0 addition — shown only if gamma active), `resolution_type` ENUM
(`identified`,`marked_absent`,`unresolvable`).
**Invariant:** resolving a PV case here **never** writes to `Students_Encoding` — only
optionally to `seat_grid_history` when `resolution_type = 'identified'` [§51.1, structurally
verified in §56.1].

## 23. `seat_grid_history` **(NEW — v5.0)**

**Purpose:** Probabilistic, adaptive grid-position distribution per student per
classroom/section, learned only from reliable evidence. Extends the existing recognition
schema; it is the **only** new table required for historical seat-grid intelligence (§27
principle: extend before duplicating).
**PK:** `id`. **FKs:** `usn`, `classroom_id`, `section_id`.
**Constraint:** `UNIQUE(usn, classroom_id, section_id, grid_row, grid_col)`.
**Key fields:** `observation_count`, `probability` (derived — this cell's share of the
student's total reliable observations), `first_observed_at`, `last_observed_at` (used to
detect/adapt to seat changes).
**Index:** `(usn, classroom_id, section_id)` — primary lookup for gamma computation.
**Invariants [FROZEN, §22.2–§22.4]:**
- Written to **only** from `CONFIRMED` track finalization and faculty-confirmed
  `pending_verification_reviews` (`resolution_type = 'identified'`) — **never** from
  `CANDIDATE`/`UNRESOLVED` tracks.
- **Read-only contextual input** to §17.2 Step 2's `grid_context_score`; never queried to
  produce a candidate identity on its own.
- No permanent seat lock — distribution adapts if a student changes seats.

## 24. `student_profile_survey`

**PK:** `id`. **FK:** `usn` (UNIQUE NOT NULL).
**Sensitive fields:** `family_income_bracket`, `parental_education_level` — **access:
HOD/Principal API only** [§5, §43].
**Other fields:** `scholarship_status`, `extra_curricular_participation`,
`sports_participation`, `study_hours_per_week_self_reported` (low reliability, self-reported).

## 25. `assignments`

**PK:** `id`. **FKs:** `faculty_id`, `subject_id`, `section_id`.
Key fields: `release_date`, `deadline`, `max_marks`.

## 26. `assignment_submissions`

**PK:** `id`. **Constraint:** `UNIQUE(assignment_id, usn)`.
**FKs:** `assignment_id`, `usn`. Status ENUM: `not_submitted`,`submitted`,`late_submitted`.

## 27. `examinations`

**PK:** `id`. **FKs:** `semester_id`, `subject_id`, `section_id`, `scheduled_by`.
Key fields: `max_marks`, `pass_threshold` (marks below this trigger a warning).

## 28. `marks`

**PK:** `id`. **Constraint:** `UNIQUE(examination_id, usn)`.
**FKs:** `examination_id`, `usn`, `entered_by`.
**Key field:** `is_published` BOOLEAN — **marks are not visible to students until TRUE**
[§39.1, FROZEN acceptance criterion].

## 29. `leave_requests`

**PK:** `id`. **FKs:** `faculty_id`, `approved_by` (nullable).
Status ENUM: `pending`,`approved`,`rejected`.

## 30. `class_swap` — see #13 above.

## 31. `warnings`

**Purpose:** First-class, real-data-driven warning system (§37) — not decorative.
**PK:** `id`. **FK:** `user_id` (recipient), `subject_id`/`session_id` (nullable).
Key fields: `type`, `severity` ENUM (`info`,`warning`,`critical`), `is_active`,
`generated_at`,`acknowledged_at`,`resolved_at`.
**Invariant:** all thresholds that generate warnings are institution-configurable, never
hardcoded [FROZEN].
**Index:** `(user_id, is_active)`.

## 32. `audit_log`

**Purpose:** Append-only log of every sensitive operation.
**PK:** `id` (BIGSERIAL — high write volume). **FK:** `user_id` (nullable — NULL for
system-initiated ops).
Key fields: `action`, `entity_type`, `entity_id` (TEXT), `ip_address`, `user_agent`,
`timestamp`, `metadata JSONB`.
**Access:** read-only to HOD/Principal; write is system-only [FROZEN].
**Indexes:** `(user_id, timestamp)`, `(entity_type, entity_id)`, `(timestamp)` — consider
monthly partitioning at scale.

## 33. `chatbot_conversations`

**PK:** `id`. **FK:** `user_id`. `messages JSONB` — array of `{role, content, timestamp}`.
Persists across page navigation; chatbot component mounted once in `base.html`, never
recreated [§41.3].

## 34. `projects`

**PK:** `id`. **FKs:** `usn`, `semester_id`. Status ENUM:
`in_progress`,`submitted`,`completed`.

## 35. `session_checkpoints` (referenced in §47.3 for crash recovery)

**Purpose:** Compressed session-state snapshots written at configurable intervals (e.g. every
5 minutes) for in-memory `TrackEvidence` crash recovery during an active session. Documented
here for completeness per §47.3; exact column shape is an implementation detail resolved
during Phase 5 build-out, not a v5.0 frozen schema requirement.

---

## Assignments, Marks, Leave, Class Swap — cross-reference note

Per the instruction to document these explicitly: **Assignments** = table #25/#26,
**Marks** = table #28 (examinations + marks), **Leave** = table #29 (`leave_requests`),
**Class Swap** = table #13 (`class_swap`). No additional tables are required for these — the
PRD's schema already covers them without duplication.

---

## Historical-Data Requirements Summary (cross-reference)

| Requirement | Enforced by |
|---|---|
| Section changes are historical, not destructive overwrites | `section_enrollments` (`valid_from`/`valid_to`), never mutate past `Attendance_Session.section_id` |
| Historical attendance retains its original academic context | `Attendance_Session` FKs to `Timetable` frozen at creation time; denormalized `section_id`/`subject_id` on the session row |
| Faculty deactivation does not break historical records | `Master_Faculty.is_active` soft-delete; FKs from historical records remain valid |
| Timetable modifications do not rewrite historical sessions | `Attendance_Session.timetable_id` FK preserves context as of creation; editing `Timetable` only affects future session creation |
| Attendance corrections are append-only | `attendance_corrections` — insert-only, `Attendance_Record` base row untouched |
| Biometric gallery updates cannot occur silently from Pending Verification | `Students_Encoding` writable only by enrollment/re-enrollment pipelines (§7.3, §7.6); PV writes to `pending_verification_reviews`/`seat_grid_history` only |
| Camera URLs are database configuration, not hard-coded constants | `classrooms.cctv_rtsp_url` (encrypted), read at runtime, never in code |

---

## 12. Tables Explicitly NOT Created

Per PRD §28, do not invent these:

| Would-be table | Why it does not exist |
|---|---|
| `dropout_predictions` (as a store) | Computed on demand; use a materialized view if caching is needed |
| `attendance_by_month` | This is a query, not a table |
| `student_attendance_summary` | Computed from `Attendance_Record` at query time |
| `daily_attendance` | Replaced entirely by `Attendance_Session` + `Attendance_Record` |
| `attendance_1A`, `attendance_1B`, etc. | Explicitly prohibited — one attendance table architecture (§27 principle) |
| `student_seat_assignments` (permanent seat lock) | Explicitly prohibited — §22.3 requires probabilistic, adaptive seat history, never a permanent mapping |

---

## Indexing Strategy (cross-reference PRD §30)

See `ARCHITECTURE.md` for query-flow context. Critical indexes (verbatim from PRD §30) cover:
session lookup by date+section, by faculty, by classroom; active/scheduled session polling;
student attendance history; session roll-up; below-threshold attendance reporting; gallery
lookup (`Students_Encoding(usn, is_active, model_version_id)`); grid context lookup
(`seat_grid_history(usn, classroom_id, section_id)`); active warnings; audit log queries. These
are to be created verbatim during Phase 1 table creation — do not reduce or reinterpret them.

---

*Do not add tables, columns, or relationships beyond what is specified above without a
corresponding entry in `DECISIONS.md` explicitly citing new PRD authority — the PRD is frozen.*
