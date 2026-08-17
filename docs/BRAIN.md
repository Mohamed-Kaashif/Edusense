# BRAIN.md — Project Memory

> Authoritative source: **FINAL FROZEN PRD v5.0** (Smart Attendance & Academic ERP).
> This file is the fast-context entry point for any future engineering session (human or AI).
> If this file conflicts with the PRD, the PRD wins. If this file conflicts with code, investigate — do not assume the code is correct.

---

## 1. Project Purpose

A unified platform for Tier-3 schools/colleges that replaces manual, CSV-based academic
administration with:

1. **Automated CCTV-based attendance** — identifying ~60–100 students per classroom from a
   single fixed 1080p camera, using temporal evidence accumulation rather than single-frame
   guesses.
2. **A full Academic ERP** — timetable, assignments, marks, examinations, SGPA/CGPA, warnings,
   dropout-risk decision support — layered on top of a stable attendance engine.

Half B (ERP) depends on Half A (attendance engine). **No ERP feature is built before the
attendance engine is stable and validated.** [FROZEN, PRD §6]

---

## 2. Current Implementation State

**Phase: Pre-implementation / Documentation & Control Layer Setup.**

The project is transitioning from a previous Excel/CSV-oriented implementation toward the
PostgreSQL-backed architecture defined by the frozen PRD v5.0. No PRD-defined schema,
pipeline, or ERP code has been written yet under this documentation regime.

See `IMPLEMENTATION_PLAN.md` for the fixed phase order and `TODO.md` for the active backlog.

---

## 3. Frozen Architectural Principles

- PostgreSQL is the **single source of truth** for all structured data. No CSV, no secondary
  databases, no separate vector store. [PRD §27]
- **pgvector** inside PostgreSQL is used for embedding storage/search — no Pinecone, Weaviate,
  or other vector database. [PRD §27, NG11]
- **Modular monolith** architecture — not microservices. [PRD NG12]
- Derived values (CGPA, `attendance_rate`, `assignments_submitted`, `past_failures`, age) are
  **never stored as static columns** — always computed at query time. [PRD §27, §40c.1]
- Historical records are **preserved, never destructively overwritten**: soft-deletion for
  students/faculty, append-only corrections for attendance, deactivation (not deletion) of old
  embeddings.
- Session/attendance state machine is enforced **at the database level**
  (`UNIQUE(timetable_id, date)`), not only in application code.
- Every biometric operation is logged to `audit_log`, including reads.
- One attendance table architecture: `Attendance_Session` + `Attendance_Record` only. **No
  per-section/per-classroom/per-date/per-semester attendance tables.**
- No table is created without a clearly justified, non-duplicative responsibility.

---

## 4. Frozen Recognition Philosophy — Strategy D

**Strategy D: Temporal Evidence Gallery Matching** is the sole production recognition strategy.
It is not one option among several — it is the frozen architecture. [PRD §1, §58]

Core tenets:

- Never finalize identity from a single frame/observation.
- Accumulate quality-filtered face embedding + facial geometry evidence across **multiple
  independent observations** over the attendance window.
- **False positives are worse than false negatives.** Uncertainty routes to Pending
  Verification, never to a guessed identity. [PRD §58]
- A single high-confidence anomalous observation must never override accumulated
  contradictory evidence (mean-of-top-K aggregation + candidate-flip tracking +
  `MIN_CONFIRMED_OBSERVATIONS`). [PRD §17.3]

### Evidence hierarchy (absolute, never reordered)

| Tier | Evidence | Role |
|---|---|---|
| PRIMARY | Face embedding / gallery similarity | Can independently identify a student |
| SECONDARY | Facial geometry | Confirmation / tiebreaker only; never sole basis |
| STABILIZER | Temporal consistency (multi-observation accumulation) | Resists single-frame error |
| CONTEXTUAL | Historical seat-grid position | Can only strengthen/weaken an *already-proposed* candidate |

---

## 5. Frozen Attendance Workflow

- **10-minute total attendance window** per session. [PRD §18, FROZEN]
- Within that window, a **2-minute intensive/active observation period** runs full recognition
  at the configured sampling interval on all tracks.
- After the intensive phase, **continued (reduced) observation/monitoring** runs for the
  remainder of the 10-minute window — recognition keeps running for unresolved/candidate
  tracks; confirmed tracks get lightweight spot-checks only.
- **This must never be documented or implemented as "attendance happens for 2 minutes."** The
  2-minute figure is a phase *inside* the 10-minute window, not the whole session. [PRD §18,
  explicit anti-drift warning]
- Unresolved/candidate/contradictory tracks at window close → **Pending Verification**, not a
  guess and not automatic absence.

---

## 6. Frozen Role Model

Four roles only: **Student, Faculty, HOD, Principal.**

- **HOD** and **Principal** are role *values* on the faculty/user record — **not separate
  entities**.
- **Class Teacher** = a Faculty member with a section-scoped privilege flag (`is_class_teacher`)
  — **not a fifth role**. [PRD §5, FROZEN]

Backend enforces all permissions (RBAC at the API/query layer, e.g.
`WHERE faculty_id = :current_user`). Frontend role-hiding is supplementary only, never
authoritative. [PRD §5, §42.2, §52]

---

## 7. Frozen Camera Architecture

- **One fixed 1080p CCTV camera per classroom.** [PRD §10, FROZEN]
- Multiple **independent** classroom cameras exist at the system level (Camera A → Room 101,
  Camera B → Room 102, ...), each running its own independent pipeline.
- **No cross-camera identity matching. No multi-camera fusion within a single classroom.**
  [NG1, NG4]
- **No 4K requirement** — architecture is fixed at 1080p. [NG2]
- Academic context is resolved **dynamically, per session activation**, via:

  ```
  Camera → Room → Active Timetable Entry → Section → Subject → Faculty → Attendance Session
  ```

- **No hard-coded camera URLs or room numbers anywhere in the attendance engine.** All
  resolution is via database lookups (`classrooms`, `Timetable`, `Class_Section`). [NG13, §10.2,
  verified by static-analysis acceptance criterion §56.1]

---

## 8. Frozen Database Philosophy

- PostgreSQL is the central/only database.
- **pgvector**, not a separate vector database, for 512-d embeddings and geometry vectors.
- Camera → Room → Timetable → Section → Subject → Faculty → Attendance Session resolution is
  **database-driven**, never hard-coded.
- Section changes, faculty deactivation, and timetable modifications are **historical, not
  destructive** — see `DATABASE.md` §"Historical Data Requirements".
- Biometric gallery (`Students_Encoding`) is mutated **only** by the enrollment pipeline (§7.3)
  and re-enrollment flow (§7.6) — never silently by attendance observation, Pending
  Verification, or seat-grid learning. [PRD §51.1, FROZEN]

---

## 9. Current Development Phase

**Phase 0 / Documentation Control Layer** (per `IMPLEMENTATION_PLAN.md`).

Per `IMPLEMENTATION_PLAN.md`, the very next executable phase is **Phase 1: PostgreSQL
migration and database foundation**, which itself begins with inspection of the current
Excel/CSV schema — not code changes.

---

## 10. What Is Implemented

- Nothing from PRD v5.0 scope yet. A previous Excel/CSV-oriented implementation exists as the
  legacy system being migrated away from (referenced in PRD §50, Migration).

## 11. What Is NOT Implemented

Everything in PRD Parts II–IX, including but not limited to:

- PostgreSQL schema (§28) and pgvector setup
- Student enrollment pipeline (15+1 gallery, §7–§9)
- CCTV/camera management backend (§40)
- Recognition pipeline (YOLO → tracking → face localization → quality gate → embedding →
  gallery search → geometry → temporal accumulation → grid context) (§11–§17)
- Attendance session engine / scheduler (§23–§26)
- Pending Verification workflow (§20)
- Historical seat-grid intelligence (§22) — schema/hooks are V1 scope, but production
  activation (γ > 0) is gated behind Experiment E11
- Academic ERP modules (§31–§40c): dashboards, assignments, marks, exams, SGPA/CGPA, dropout
  prediction, warnings, chatbot, notes
- Auth/RBAC refactor, audit logging, camera health monitoring, manual fallback

---

## 12. Critical Invariants — MUST NEVER BE VIOLATED

These are the highest-priority anti-drift guardrails. Any future session (human or AI) that
finds itself about to violate one of these must stop and re-read the PRD section cited.

1. **Single 1080p camera per classroom.** No 4K. No multi-camera fusion. No cross-camera
   identity matching. [§4, §10, §58]
2. **Strategy D is the only recognition strategy.** No alternative strategy may be introduced.
   [§1, §58]
3. **Attendance window = 10 minutes total**, containing a **2-minute intensive observation
   phase** — never implement or describe as "2-minute attendance." [§18, §56.1]
4. **Grid position (seat-grid) can never independently identify a student.** It may only
   strengthen/weaken a candidate *already proposed* by embedding evidence. No code path may
   query `seat_grid_history` to enumerate candidates. [§22.2, §56.1]
5. **Pending Verification instead of guessing.** Faculty can never be forced to pick an
   identity; "Unresolvable" is always valid. [§20.3]
6. **Confirmed tracks exit expensive recognition** (full gallery search stops); unresolved
   tracks keep receiving recognition attempts. Confirmed tracks still get lightweight
   presence/liveness monitoring — "confirmed" does not mean "ignored." [§17.4, §17.5]
7. **No storage of every CCTV frame.** Frame sampling at a configurable interval only. [§11.3,
   §47.2]
8. **Only required derived biometric/attendance evidence is persisted** — raw enrollment video
   is discarded after pipeline success by default. [§7.4, §44.2]
9. **PostgreSQL is the central database; pgvector, not a separate vector DB.** [§27, NG11]
10. **Modular monolith**, not microservices. [NG12]
11. **No hard-coded camera URLs or room numbers** in the attendance/recognition engine —
    Camera → Room → Timetable → Section → Subject → Faculty resolution is fully database-driven.
    [§10.2, NG13]
12. **Backend-enforced RBAC.** UI hiding is never sufficient authorization. [§42.2, §52]
13. **Historical records must not be silently rewritten.** Section transfers, faculty
    reassignment, and timetable edits preserve original historical context; attendance
    corrections are append-only. [§24.3, §40b, §51]
14. **Biometric gallery (`Students_Encoding`) is never silently mutated** by attendance
    observation, faculty PV confirmation, or seat-grid learning — only by explicit
    enrollment/re-enrollment/model-update flows. [§51.1]
15. **Super-resolution is not on the production recognition path.** Experimental only, and only
    if proven zero false-positive-rate increase. [§13.2, §60]

---

## 13. Current Next Steps

1. Confirm this documentation control layer (`BRAIN.md`, `CHANGELOG.md`, `ARCHITECTURE.md`,
   `DATABASE.md`, `IMPLEMENTATION_PLAN.md`, `DECISIONS.md`, `TODO.md`) with the project owner.
2. Begin **Phase 1, Step 1**: *Inspect current Excel/CSV schema* (see `IMPLEMENTATION_PLAN.md`
   §Phase 1). Do **not** skip ahead to migrations, table creation, or signup refactoring.
3. No source code is to be written, no database is to be migrated, and no signup page is to be
   touched until Phase 1's database-foundation steps are complete and validated (§56.1, §59 not
   yet applicable — that's runtime validation; Phase 1 is structural).

---

*This file must be updated whenever a frozen principle's implementation status changes. It must
never be edited to weaken, reinterpret, or remove a FROZEN requirement from the PRD.*
