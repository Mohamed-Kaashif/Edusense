# ARCHITECTURE.md — Target System Architecture

Source of truth: **FINAL FROZEN PRD v5.0**. This document describes the target architecture
only — nothing here has been implemented yet (see `BRAIN.md` §2, §10–§11).

---

## 1. System Shape

Two interlocked halves, Half A a hard prerequisite for Half B [PRD §6]:

- **Half A — CCTV Attendance Engine** (primary technical challenge)
- **Half B — Academic ERP** (built on top of a stable, validated Half A)

**Modular monolith** [NG12], single PostgreSQL database [§27], no microservices, no separate
vector database [NG11].

---

## 2. Component Map

| Component | Responsibility |
|---|---|
| **Frontend** | Role-aware server-rendered pages sharing one `base.html` shell (navbar, sidebar, persistent chatbot, notifications) [§41] |
| **Backend** | Modular monolith; all RBAC enforcement, session/timetable scheduling, recognition pipeline orchestration, ERP business logic |
| **PostgreSQL** | Single source of truth for all structured data — academic, attendance, biometric, audit [§27] |
| **pgvector** | Extension inside PostgreSQL for 512-d face embeddings + geometry vectors; no external vector DB [§16.3, NG11] |
| **Authentication** | Unified `users` table; bcrypt/argon2id; JWT or server session [§42.1] |
| **RBAC** | Backend middleware enforced on every endpoint; frontend hiding is supplementary only [§42.2, §52] |
| **Academic ERP modules** | Timetable, assignments, marks, exams, SGPA/CGPA, warnings, dropout risk, notes, projects, leave/swap [Part VI] |
| **CCTV subsystem** | Per-classroom independent inference pipeline instances; camera management; camera health [§10, §40, §46] |
| **Recognition pipeline** | YOLO → tracking → face localization → quality gate → embedding → gallery search → geometry → temporal evidence → grid context → decision [§11–§22] |
| **Attendance session lifecycle** | Scheduler-driven state machine: scheduled → active → finalized/cancelled [§23] |
| **Pending Verification** | Human-in-the-loop resolution queue for unresolved/contradictory tracks [§20] |
| **Camera health** | Heartbeat monitoring, offline detection, failure escalation, manual fallback [§46] |
| **Historical seat-grid intelligence** | Contextual-only positional evidence layer, schema/hooks in V1, production weight gated by Experiment E11 [§22] |
| **Audit logging** | Append-only log of all sensitive reads/writes, especially biometric access [§45] |

---

## 3. Recognition Pipeline — Flow

This is the frozen conceptual flow. No stage may be skipped, reordered, or replaced. [§10, §17]

```
Camera
  |
  v
YOLO person detection
  |
  v
Tracking (ByteTrack, primary)
  |
  v
Face localization (within person crop, not full frame — SCRFD primary)
  |
  v
Face quality gate (pixel height, blur, illumination, pose angle, occlusion, confidence, multi-face)
  |
  v
Face embedding (AdaFace primary / ArcFace baseline, 512-d, model_version tagged)
  |
  v
Section-scoped gallery comparison (pgvector cosine search, section-only candidates)
  |
  v
Facial geometry confirmation/support (secondary signal, alpha >> beta)
  |
  v
Temporal evidence accumulation (quality-weighted top-K aggregation, per track_id, Strategy D)
  |
  v
Historical grid contextual evidence (gamma; only scores candidates already in embedding top-K;
gamma = 0 until Experiment E11 validates a data-sufficiency threshold)
  |
  v
Combined confidence
  |
  v
Confirmed / Pending Verification / Unresolvable
```

Parallel to embedding generation: **liveness check** (passive; track-motion statistics +
passive anti-spoofing model) runs alongside embedding generation on the same preprocessed
crop [§14].

### Evidence weighting

```
observation_confidence[candidate] =
      alpha * embedding_score[candidate]
    + beta  * geometry_score[candidate]
    + gamma * grid_context_score[candidate]      (gamma starts at 0; §22.5 data-sufficiency gate)

quality_weighted = observation_confidence * quality_score
```

`alpha >> beta` always. `gamma` only ever scores a candidate that already exists in the
embedding top-K — the grid layer is **never** queried independently to produce a candidate
list [§22.2, structurally enforced].

### Track status state machine

```
UNRESOLVED -> OBSERVING -> CANDIDATE -> CONFIRMED -> (lightweight monitoring)
                 |             |
                 +---> PENDING_VERIFICATION (contradiction / window end / liveness failures)
                                  |
                                  +---> UNRESOLVABLE (terminal, faculty-set)
```

- `CONFIRMED` tracks stop full gallery search; they continue to be tracked by
  YOLO/ByteTrack and receive periodic (e.g. every 30s, configurable) quality-only spot checks.
  A substantially different appearance re-opens the track to `CANDIDATE`. [§17.5]
- Only `UNRESOLVED` / `OBSERVING` / `CANDIDATE` tracks undergo full recognition at each sample
  interval — this is the **iterative shrinking candidate pool**, the primary performance
  optimization [§17.4, §19].

---

## 4. Academic Context Resolution — Flow

```
Camera (classrooms.cctv_rtsp_url — fixed hardware installed in a room)
  |
  v
Room (classrooms.id)
  |
  v
Active Timetable Entry (Timetable row matching classroom_id + day_of_week + current time)
  |
  v
Section (Timetable.section_id)
  |
  v
Subject (Timetable.subject_id)
  |
  v
Faculty (Timetable.faculty_id, or class_swap.substitute_faculty_id if an approved swap exists)
  |
  v
Attendance Session (created by the scheduler for this timetable_id + date)
```

This resolution runs **on every session activation**, dynamically. The same physical camera
stays installed in a room while different subjects/sections rotate through across the day; the
Timetable/Scheduler — never the camera — determines active academic context [§10.2].

**No room numbers or camera stream URLs are ever hard-coded into the attendance engine.** All
resolution is via database lookups against `classrooms`, `Timetable`, `Class_Section` [NG13,
verified by static-analysis acceptance criterion in §56.1].

---

## 5. Evidence Hierarchy (cross-reference `BRAIN.md` §4)

| Tier | Signal | Can independently identify? |
|---|---|---|
| **PRIMARY** | Face embeddings / gallery similarity | Yes |
| **SECONDARY** | Facial geometry | No — confirmation/tiebreaker only |
| **CONTEXTUAL** | Temporal consistency | No — stabilizer across observations |
| **CONTEXTUAL** | Historical seat-grid position | No — can only strengthen/weaken an existing candidate |

---

## 6. Attendance Session Lifecycle

```
SCHEDULED
   |
   |  scheduler detects period start
   v
ACTIVE  -------------------------> camera_failure_detected = TRUE
   |                                  -> faculty notified
   |                                  -> manual fallback available
   |  evidence window (10-min attendance window, §18) completes + finalization buffer
   |
   +----------------+----------------+
                     v                v
                FINALIZED        CANCELLED
             (normal completion)  (leave/holiday/HOD approval/
                                    total CCTV failure w/ no fallback)
```

`Attendance_Session` creation is **idempotent**:
`UNIQUE(timetable_id, date)` + `ON CONFLICT (timetable_id, date) DO NOTHING` — a scheduler
restart must never create a duplicate session [§23.3].

### Attendance window detail (10 min total / 2 min intensive phase)

```
session_start
  |
  v
ATTENDANCE WINDOW OPENS (10 minutes total, configurable default)
  |
  v
observation_start
  |
  v
INTENSIVE OBSERVATION PERIOD (~2 minutes, configurable default, WITHIN the 10-minute window)
  - full recognition on every sampled interval, every track
  - no attendance records written yet
  |
  v
observation_completion
  |
  v
CONTINUED OBSERVATION (remainder of the 10-minute window)
  - recognition continues for unresolved/candidate tracks
  - confirmed tracks remain in lightweight monitoring
  - late arrivals continue to create/extend tracks
  |
  v
Evidence window closes at the 10-minute mark
  |
  v
Pending Verification (still-unresolved/candidate/flagged tracks route here)
  |
  v
Attendance_Record finalized: present / pending_verification / absent
```

This is never "capture one image then wait" and never "attendance happens for 2 minutes" —
see `BRAIN.md` invariant #3 [§18].

---

## 7. Pending Verification

```
Track enters PV when:
  - candidate_flip_count > CONTRADICTION_THRESHOLD, OR
  - window ends while still OBSERVING/CANDIDATE/UNRESOLVED, OR
  - liveness failures exceed threshold, OR
  - manually flagged

Faculty review sees:
  - up to 4 highest-quality face crops
  - system's top-3 candidate suggestions ("suggestions only — confirmation required")
  - full section roster + expected strength
  - session timestamp/period

Faculty actions:
  - Identify  -> attendance_corrections + Attendance_Record.status = 'present'
  - Mark Absent -> correction record, status = 'absent'
  - Unresolvable -> terminal, pending_verification_reviews.resolution_type = 'unresolvable'
    (ALWAYS a valid choice — faculty is never forced to pick an identity)
```

Every PV review is recorded in `pending_verification_reviews`: crops shown, candidates listed
with scores, reviewer, timestamp, decision — the audit trail for the most
human-judgment-sensitive step [§20.3].

**Human confirmation never silently mutates `Students_Encoding`.** Confirmed identity +
observation + geometry + grid position + session context may be retained as high-quality
labelled historical evidence (improves future `seat_grid_history` context) but never becomes an
enrollment embedding [§20.3, §51.1].

---

## 8. Camera Health

```
Inference process updates camera_health.last_heartbeat every N seconds (default 30s)
  |
  v
Health monitor: no heartbeat for > 2x interval -> status: online -> offline
  |
  v
On transition to offline during ACTIVE session:
  1. Attendance_Session.camera_failure_detected = TRUE
  2. CAMERA_FAILURE warning generated (assigned faculty + HOD)
  3. Faculty portal shows prominent Manual Attendance notification
  4. Inference process stops attempting the unavailable stream
  5. Session stays ACTIVE (not cancelled) — manual records can still be written
  |
  v
On recovery: if still within observation window, CCTV resumes;
if finalization buffer has passed, session finalizes with partial evidence.
```

**Camera failure must never automatically mark every student absent.** [§26.2, §46.2, invariant
in `BRAIN.md`]

---

## 9. Historical Seat-Grid Intelligence

- Each classroom has a configurable grid (`grid_rows` x `grid_cols`, default 3x3) owned by that
  classroom/camera record [§22.1].
- `seat_grid_history` stores a **probabilistic, adaptive** distribution per
  student/classroom/section — **never a permanent seat lock**. Learned only from `CONFIRMED`
  tracks or faculty-confirmed PV resolutions — **never** from `CANDIDATE`/`UNRESOLVED` tracks
  [§22.3, §22.4].
- Grid context (`gamma`) is present in schema/pipeline from V1 but **contributes zero score
  until Experiment E11 validates a data-sufficiency threshold** per classroom/section [§22.5].
- Structural invariant: grid evidence can only be added to a candidate that already appears in
  the embedding top-K — there is no code path that queries `seat_grid_history` to independently
  enumerate candidates [§22.2, §56.1 acceptance criterion].

---

## 10. Audit Logging

Every sensitive operation (embedding read/write, attendance correction, PV resolution, marks
entry/publish, role change, section transfer, faculty assignment change, timetable
modification, camera CRUD, leave/swap approval) writes to `audit_log` (or a richer
purpose-built table like `attendance_corrections` / `pending_verification_reviews`) [§45].
Audit logs are **read-only** to HOD/Principal; write is system-only [§5, §45].

---

## 11. Concurrency Model

Each classroom's CCTV pipeline is an **independent inference process instance**. Instances
share only the PostgreSQL database — never in-memory inference state. Concurrent
`Attendance_Session`/`Attendance_Record` writes do not conflict because each session owns its
own `session_id` and records are keyed `UNIQUE(session_id, usn)` [§24.2, §47.6, §49].

---

*This document describes target architecture per PRD v5.0 only. Do not add components,
strategies, or data stores not present in the PRD (see `DECISIONS.md` and the anti-drift rules
in `BRAIN.md` §12).*
