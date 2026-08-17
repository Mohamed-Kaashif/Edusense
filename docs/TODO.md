# TODO.md — Engineering Backlog

Cross-reference: `IMPLEMENTATION_PLAN.md` for phase dependencies, `BRAIN.md` §12 for invariants
that must not be violated while working any item below.

---

## NOW

_Immediate database migration work only (Phase 1). Nothing else belongs in NOW._

- [ ] Inspect current Excel/CSV schema — catalog every sheet/column, sample data,
      known data-quality issues.
- [ ] Produce explicit field-to-column mapping: legacy CSV/Excel fields → `DATABASE.md`
      entities/columns.
- [ ] Identify missing/invalid legacy data (nulls, duplicates, orphaned refs, malformed dates,
      inconsistent section/department labels).
- [ ] Write versioned, reversible migrations implementing the schema in `DATABASE.md` exactly
      (no invented tables, no omissions).
- [ ] Create tables + constraints + indexes exactly as documented (`DATABASE.md` §"Indexing
      Strategy" and per-table notes).
- [ ] Enable the `pgvector` extension.
- [ ] Seed only appropriate reference data (`academic_years`, `semesters`, `departments`
      baseline) — no placeholder biometric/attendance data.
- [ ] Write the migration/import script for legacy → normalized schema.
- [ ] Import existing data without losing historical information (legacy attendance flagged
      `is_manual_override = TRUE`; legacy single-face encodings flagged `pose_label='legacy'`
      per §50.2/§50.3).
- [ ] Validate row counts and relationships post-import.
- [ ] Verify application/database connectivity in a non-production environment.
- [ ] Document rollback strategy (tested down-migrations, or documented reason one isn't
      possible).

---

## NEXT

_Phase 2 onward — do not start until Phase 1 items above are `VERIFIED` in `CHANGELOG.md`._

- [ ] Phase 2: Refactor student signup/enrollment onto the new PostgreSQL schema, including the
      consent gate (`consent_given_at`), 15-second guided video capture, and background
      enrollment pipeline stages (frame extraction → quality filter → pose classification →
      diversity selection → embedding/geometry extraction → representative generation →
      quality validation → storage).
- [ ] Phase 3: CCTV/camera configuration and camera-management backend (`classrooms` CRUD,
      connectivity test, `camera_health` heartbeat wiring, grid config UI).

---

## LATER

_Explicitly deferred — do not begin until their stated dependencies in `IMPLEMENTATION_PLAN.md`
are met._

- [ ] Phase 4: Recognition pipeline integration (YOLO/ByteTrack, face localization, quality
      gate, embedding, section-scoped gallery search, camera→room→timetable resolution).
- [ ] Phase 5: Attendance session engine + temporal evidence accumulation + confirmed-track
      short-circuiting + 10-minute window / 2-minute intensive phase timing + finalization.
- [ ] Phase 6: Pending Verification workflow + faculty review UI + audit trail +
      `seat_grid_history` write-path (gamma = 0 initially).
- [ ] Phase 7: Timetable scheduler + session state machine + `class_swap` + `camera_health`
      monitoring + manual fallback + full Camera Management UI/backend.
- [ ] Phase 7.5: Experiments E3–E5, E7–E8, E10 (requires a working pipeline).
- [ ] Phase 8: Role dashboards + Role-Permission Matrix enforcement + shared layout + persistent
      chatbot + warnings system + Live Camera Portal.
- [ ] Phase 9: Assignments + marks + examinations.
- [ ] Phase 9.5: Experiment E11 (seat-grid data-sufficiency threshold); gamma activation if
      validated.
- [ ] Phase 10: SGPA/CGPA (after institution confirms grading policy) + dropout prediction.
- [ ] Phase 11: Leave management + class substitution UI + notes + projects + remaining ERP.
- [ ] Phase 12: Full E10 end-to-end validation; production hardening; threshold finalization.

---

## BLOCKED / REQUIRES DECISION

_Nothing is currently blocked — Phase 1 has no external dependency. Populate this section as
real blockers arise (e.g. awaiting institution's SGPA/CGPA grading formula for Phase 10, per
§39.2, or awaiting legal counsel review of DPDP 2023 compliance obligations per §44.4)._

- [ ] Institution's official grading formula / grade-point scale — required before SGPA/CGPA
      activation (Phase 10). [§39.2, `[EXP-REQUIRED]` for formula, not for the "compute
      dynamically, never store statically" architecture]
- [ ] Legal counsel review of DPDP 2023 / applicable state regulation compliance for biometric
      consent and retention — recommended before production biometric capture begins. [§44.4]
- [ ] Institution-specific decision: retention policy for encrypted representative face crops
      (used for PV review, model-upgrade reprocessing, manual audit). [§7.4]

---

*Do not clutter NOW with camera/recognition implementation work — that belongs in NEXT/LATER
per the fixed phase order in `IMPLEMENTATION_PLAN.md`.*
