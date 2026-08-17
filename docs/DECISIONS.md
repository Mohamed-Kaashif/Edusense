# DECISIONS.md — Architecture Decision Record

All decisions below are recorded from **FINAL FROZEN PRD v5.0** and are marked **FROZEN**
unless the PRD itself explicitly designates the value as `[EXP-REQUIRED]` (subject to
calibration by a named experiment, without changing the underlying architecture) or `[FUTURE]`
(explicitly deferred). No decision here may be reopened, reinterpreted, or replaced with an
alternative without a formal PRD revision — this file has no authority to unfreeze anything.

Format: **Decision — Status — Rationale — PRD reference.**

---

### ADR-001: Why PostgreSQL
**Status: FROZEN**
PostgreSQL is the single source of truth for all structured data — academic, attendance, and
biometric. Avoids the complexity and consistency risk of multiple data stores; pgvector gives
vector search without a second system. [§27]

### ADR-002: Why pgvector
**Status: FROZEN**
At institution scale (~960–1,600 vectors per section search), brute-force cosine search inside
PostgreSQL via `pgvector`'s `<=>` operator is sub-millisecond. A separate vector database
(Pinecone, Weaviate, etc.) adds operational complexity with no benefit at this scale. [§16.3,
NG11]

### ADR-003: Why Modular Monolith
**Status: FROZEN**
Simpler to deploy and operate in a Tier-3 institution than a microservices architecture; the
system's scale does not justify the operational overhead of service decomposition. [NG12]

### ADR-004: Why Single Camera Per Classroom
**Status: FROZEN**
Multi-camera adds cross-camera re-identification complexity that is explicitly out of scope.
One fixed camera per classroom keeps the pipeline tractable and avoids identity-fusion errors
across viewpoints. [§10, NG1, NG4]

### ADR-005: Why 1080p
**Status: FROZEN**
Hardware quality/placement is configurable within the 1080p constraint; 4K is not a
requirement. Camera mount position is validated by Experiment E1 to maximize usable face pixel
height within this constraint — the resolution itself is not up for revision. [NG2, §54 E1]

### ADR-006: Why Strategy D (Temporal Evidence Gallery Matching)
**Status: FROZEN**
Strategy D is the sole production recognition strategy — it is not selected competitively
against alternatives; it is the frozen architecture. Repeated, quality-filtered observation
accumulation over a window is fundamentally more reliable for CCTV-scale recognition than
single-frame classification. [§1, §58]

### ADR-007: Why Temporal Evidence (multi-observation accumulation)
**Status: FROZEN**
A fixed classroom camera sees students at varying angles/lighting/expression across a session;
no single frame is reliable evidence. Quality-weighted top-K aggregation across multiple
observations resists both noisy single frames and adversarial/anomalous single observations.
[§17.1–§17.3]

### ADR-008: Why Quality Filtering (mandatory quality gate)
**Status: FROZEN**
Forcing poor-quality observations (blurred, badly lit, extreme pose, low confidence,
multi-face) through recognition contaminates temporal evidence and increases false-positive
risk. No face observation bypasses the gate; a discarded observation does not discard the
track — it simply contributes no evidence this interval. [§13.1]

### ADR-009: Why Unresolved Tracks Remain Candidates
**Status: FROZEN**
"Not detected this interval" is not "absent." Unresolved/candidate tracks continue to be
tracked (YOLO/ByteTrack) and re-attempted at each sampling interval throughout the window,
because evidence can still accumulate for a hard-to-see student (back row, turned head,
occlusion). [§17.6, §19]

### ADR-010: Why Confirmed Tracks Exit Expensive Recognition
**Status: FROZEN**
Running full gallery search on already-confirmed students at every interval wastes GPU compute
with no accuracy benefit and prevents scaling to realistic classroom sizes. Confirmed tracks
move to lightweight monitoring (periodic quality-only spot-check); this is the primary
performance optimization of Strategy D. [§17.4, §17.5, §19.2, §47.1]

### ADR-011: Why Pending Verification Exists
**Status: FROZEN**
False positives are worse than false negatives. When evidence is contradictory, insufficient,
or the window closes without resolution, the system routes to human review rather than
guessing. Faculty is never forced to pick an identity — "Unresolvable" is always valid.
[§20.1–§20.3, §58]

### ADR-012: Why Facial Geometry Is Secondary
**Status: FROZEN** (weighting itself is `[EXP-REQUIRED]`, see below)
Facial geometry is never used as the sole identity basis and never overrides strong
contradictory embedding evidence — it is a confirmation/tiebreaker signal only. This hierarchy
(embedding primary, geometry secondary, temporal stabilizer, grid contextual) is absolute and
does not depend on calibration outcomes. [§9.1]

### ADR-013: Why Seat-Grid Is Contextual Only
**Status: FROZEN**
Seat-grid position can strengthen or weaken an already-plausible candidate proposed by
embedding evidence — it must never generate an identity candidate on its own, never override
contradictory embedding evidence, and never mark a student present without facial evidence
confirming it. This is enforced structurally: `grid_context_score` is only ever added to a
candidate already present in the gallery's top-K embedding matches. [§22.2, §22.7]

### ADR-014: Why Cross-Camera Matching Is Prohibited
**Status: FROZEN**
The architecture assumes no shared identity space across classroom cameras; each camera's
pipeline is independent. Introducing cross-camera re-identification is a materially different
(and out-of-scope) engineering problem. [NG1, NG4, §10]

### ADR-015: Why Camera → Room → Timetable Resolution Is Database-Driven
**Status: FROZEN**
The camera never determines subject/section/faculty — it only establishes the physical
classroom source. Academic context is resolved dynamically on every session activation via
database lookups (`classrooms`, `Timetable`, `Class_Section`), because the same physical camera
serves rotating subjects/sections across the day. Hard-coding room numbers or stream URLs into
the recognition engine would break this rotation and violate NG13. [§10.2]

### ADR-016: Why Historical Records Are Immutable / Context-Preserving
**Status: FROZEN**
Section transfers, faculty deactivation, and timetable edits must never silently rewrite past
attendance, marks, or assignment records. Historical FKs are preserved as of the time of
creation; corrections are append-only (`attendance_corrections`); old biometric embeddings are
deactivated, not deleted. This makes the system historically auditable end to end. [§24.3,
§34.1, §34.2, §40b, §51]

---

## Decisions Marked `[EXP-REQUIRED]` (frozen architecture, calibrated parameters)

These are **not** open architectural questions — the mechanism is frozen; only numeric/model
parameters are subject to the named experiment. If an experiment shows a weight should be
zero (e.g. geometry or grid contributing no signal), that is implemented via **configuration**
(`beta = 0` / `gamma = 0`), not by removing the mechanism or writing a code branch that skips
it.

| Parameter | Calibrating experiment |
|---|---|
| Camera mount position (within 1080p) | E1 |
| Minimum face pixel height (quality gate) | E1 |
| Recognition model: ArcFace vs. AdaFace | E2 |
| Gallery size (N, around 15) | E3a |
| Representative embedding method (16th row) | E3b |
| Temporal aggregation algorithm, `HIGH_THRESHOLD`, `LOW_THRESHOLD`, `MIN_CONFIRMED_OBSERVATIONS`, contradiction threshold | E4 |
| Frame sampling interval | E5 (validation), E12 (calibration, §11.3) |
| Facial geometry weight (`beta`) | E7 |
| Passive liveness model inclusion | E8 |
| Face detector: SCRFD vs. alternatives | E6 |
| Tracker: ByteTrack vs. BoT-SORT; YOLO model variant | E9 |
| Preprocessing pipeline (denoising, etc.) | E6 |
| Historical seat-grid weight (`gamma`) and activation threshold | E11 |

---

## Decisions Marked `[FUTURE]` (explicitly out of production scope for V1)

| Item | Condition for activation |
|---|---|
| Seat-grid full production weighting (`gamma > 0`) | Schema/pipeline are V1; production weight gated by E11 |
| 4K camera support | Only if institution upgrades hardware; pipeline is camera-agnostic above frame-ingestion |
| Dual-camera / cross-camera ReID | Only if E1/E2 show 1080p single-camera is inadequate AND funded — explicitly out of current architecture scope |
| Super-resolution on production path | Only if E6 shows benefit with zero false-positive increase; never load-bearing by default |
| Mobile application | V2 |
| Real-time occupancy dashboard | V2 |

---

*No decision in this file may be marked "reconsidered" or "superseded" except by a formal PRD
revision that supersedes v5.0. This file records what was decided, not a forum for revisiting
it.*
