# IMPLEMENTATION_PLAN.md — Roadmap

Source of truth: **FINAL FROZEN PRD v5.0 §55** (Implementation Phases) reconciled with the
immediate-order instruction set. **The immediate implementation order is FIXED** — phases are
dependency-ordered and must not be reordered or parallelized in a way that breaks their stated
dependency.

---

## Immediate Order (FIXED)

```
PHASE 1  PostgreSQL migration and database foundation
PHASE 2  Refactor student signup/enrollment onto the new PostgreSQL schema + finalized
         enrollment architecture
PHASE 3  CCTV/camera configuration and camera-management backend
PHASE 4  Recognition pipeline integration
PHASE 5  Attendance session engine and temporal evidence
PHASE 6  Pending Verification and manual fallback
PHASE 7  Historical seat-grid intelligence
PHASE 8+ Remaining ERP modules and hardening (per PRD §55 full phase table below)
```

**Do not skip database validation and immediately rewrite application logic.** Phase 1 must be
fully complete and validated before any signup refactoring begins.

---

## PHASE 1 — PostgreSQL Migration & Database Foundation (detailed breakdown)

This is the only phase broken down to task level right now — it is the immediate next work.
Later phases are expanded into task-level detail only once Phase 1 is `VERIFIED` (see
`CHANGELOG.md`).

1. **Inspect current Excel/CSV schema.** Catalog every existing sheet/column, sample values,
   and known data-quality issues in the legacy implementation.
2. **Map every existing field to the new PostgreSQL schema** (see `DATABASE.md`). Produce an
   explicit field-to-column mapping table, including fields that have no PRD-schema home and
   fields that require splitting/normalizing.
3. **Identify missing/invalid legacy data** — nulls, duplicates, orphaned references, malformed
   dates, inconsistent section/department labels.
4. **Create migrations** (versioned, reversible) implementing the schema in `DATABASE.md`.
5. **Create tables** exactly as documented in `DATABASE.md` — no invented tables, no omitted
   tables.
6. **Add constraints/indexes** exactly as specified in `DATABASE.md` §"Indexing Strategy" and
   per-table constraint notes (e.g. `UNIQUE(timetable_id, date)`,
   `UNIQUE(session_id, usn)`, partial unique indexes).
7. **Enable pgvector** extension (`CREATE EXTENSION vector`) — required for `Students_Encoding`
   and any future vector columns. No separate vector database.
8. **Create seed/reference data only where appropriate** — e.g. `academic_years`, `semesters`,
   `departments` baseline rows; **do not** seed placeholder biometric or attendance data.
9. **Create migration/import script** to move legacy CSV data into the new normalized schema.
10. **Import existing data without losing historical information** — legacy attendance imports
    per PRD §50.3 (flagged `is_manual_override = TRUE`, sessions marked as predating the AI
    system); legacy single-face-encoding imports per §50.2 (`pose_label = 'legacy'`, flagged in
    `model_versions.notes`, students will need re-enrollment).
11. **Validate row counts and relationships** — every legacy row accounted for; FK integrity
    holds; no silent drops.
12. **Verify application/database connectivity** — confirm the (to-be-built) backend can
    connect, read, and write against the new schema in a non-production environment.
13. **Keep rollback strategy documented** — every migration must have a tested down-migration
    or an explicit documented reason why one isn't safe/possible.
14. **Only then begin signup refactoring** (Phase 2). Do not start Phase 2 work concurrently
    with unfinished Phase 1 validation.

**Status of Phase 1: `PLANNED`. Not started.** See `TODO.md` → NOW.

---

## Full Phase Table (PRD §55, reference for later phases)

| Phase | Deliverable | Dependencies |
|---|---|---|
| 0 | Architecture review + PRD freeze (this document set) | — |
| 0.5 | Experiments E1, E2, E6, E9 on real classroom footage | Phase 0 |
| **1** | **PostgreSQL schema, unified `users` table, auth refactor, CSV data migration** | Phase 0 |
| 2a | Student enrollment pipeline: video capture → quality → pose detection → embedding + geometry → `Students_Encoding` | Phase 1 |
| 2b | YOLO person detection + ByteTrack tracking (standalone component) | Phase 1, Phase 0.5 results |
| 3 | Face localization (SCRFD) within person crop + quality gate + preprocessing | Phase 2b |
| 4 | Embedding generation + geometry extraction + section-scoped gallery search + camera→room→timetable resolution | Phase 2a + Phase 3 |
| 5 | Per-track evidence accumulation + confidence decision + confirmed-track short-circuiting + 10-min/2-min window timing + session finalization | Phase 4 |
| 6 | Pending Verification workflow + faculty review UI + audit trail + `seat_grid_history` write-path (gamma = 0 initially) | Phase 5 |
| 7 | Timetable scheduler + session state machine + `class_swap` + `camera_health` monitoring + manual fallback + Camera Management UI/backend | Phase 5 |
| 7.5 | Experiments E3–E5, E7–E8, E10 | Phase 5–7 |
| 8 | Role dashboards (Student/Faculty/Class Teacher/HOD/Principal) + Role-Permission Matrix enforcement + shared layout + persistent chatbot + warnings system + Live Camera Portal | Phase 6 + 7 |
| 9 | Assignments + marks + examinations | Phase 8 |
| 9.5 | Experiment E11 (seat-grid data-sufficiency threshold); gamma activation if validated | Phase 7.5, sufficient production session history |
| 10 | SGPA/CGPA (after institution confirms grading policy) + dropout prediction | Phase 9 |
| 11 | Leave management + class substitution UI + notes + projects + remaining ERP | Phase 8 |
| 12 | E10 full end-to-end validation; production hardening; threshold finalization | Phase 7.5 |

> Note: the immediate fixed order at the top of this document (PHASE 1..7, then 8+) is the
> operational sequencing instruction for near-term work; the table above is the PRD's full
> reference phase table including experiments. They are consistent — "PHASE 8+" in the fixed
> order corresponds to PRD phases 8 through 12.

---

## Explicit Non-Skip Rule

**Do not allow implementation to skip database validation and immediately rewrite application
logic.** Every phase transition requires the prior phase's `CHANGELOG.md` entry to be
`VERIFIED` (or explicitly `BLOCKED` with a documented reason) before the next phase's `NOW`
items are opened in `TODO.md`.
