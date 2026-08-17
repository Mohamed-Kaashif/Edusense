# CHANGELOG

All notable changes to this project are recorded here in chronological order. This log covers
engineering/documentation changes to the project itself — it is not the product's `audit_log`
table (which records runtime data operations once the system exists).

Status vocabulary used throughout this file:

- `PLANNED` — decided, not yet started
- `IN PROGRESS` — actively being worked on
- `COMPLETED` — done, not yet verified against acceptance criteria
- `VERIFIED` — done and checked against PRD §56 acceptance criteria / experiments
- `BLOCKED` — cannot proceed, reason stated

---

## [0.1.0] — Project Foundation

**Status: COMPLETED (documentation layer only)**

- Adopted **FINAL FROZEN PRD v5.0** as the single source of truth for the Smart Attendance &
  Academic ERP project. Supersedes PRD v4.0, v3.0, v2.0, and the standalone Architecture
  Decision Document v1.0.
- Established the project's engineering control/documentation layer:
  - `BRAIN.md` — project memory (purpose, frozen principles, invariants, current state)
  - `CHANGELOG.md` — this file
  - `ARCHITECTURE.md` — target architecture and flow diagrams
  - `DATABASE.md` — target PostgreSQL schema documentation
  - `IMPLEMENTATION_PLAN.md` — fixed phase-ordered roadmap
  - `DECISIONS.md` — architecture decision record (ADR-style), all decisions marked FROZEN
  - `TODO.md` — NOW / NEXT / LATER / BLOCKED backlog
- **PLANNED**: Project is transitioning from a previous Excel/CSV-oriented implementation
  toward the PostgreSQL-backed architecture defined by the frozen PRD. **No implementation work
  has occurred yet under this documentation regime** — no schema created, no migration run, no
  signup page modified, no camera pipeline built.
- **NEXT (PLANNED)**: Phase 1 — PostgreSQL migration and database foundation (see
  `IMPLEMENTATION_PLAN.md`), beginning with inspection of the current Excel/CSV schema.

---

## [0.2.0] — Phase 1 & Phase 2 Complete
**Status: COMPLETED**

- **Phase 1**: Built clean PostgreSQL database foundation per PRD and DATABASE.md. No legacy data imported.
- **Phase 2**: Refactored student signup and profile persistence to PostgreSQL.
- Implemented explicit biometric consent.
- Integrated the Stitch Face Capture UI design exactly as specified.
- Implemented 15-second capture workflow with Front/Left/Right/Up/Down pose progression.
- Introduced model-agnostic `BiometricModelProvider` and `RepresentativeEmbeddingStrategy`.
- Set actual model and representative strategy to `PENDING` (awaiting E2 and E3b).
- Ensured transaction safety and data retention policies (raw frames are temporary and deleted).
- Added `tests/test_enrollment_flow.py` for automated coverage of the enrollment pipeline.
