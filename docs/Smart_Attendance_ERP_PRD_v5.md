# SMART ATTENDANCE & ACADEMIC ERP
## FINAL PRODUCT REQUIREMENTS DOCUMENT — VERSION 5.0

**Classification:** Implementation-Ready
**Status:** Frozen baseline — supersedes PRD v4.0, v3.0, v2.0, Architecture Decision Document v1.0, and all prior reviews
**Decision tags:** `[FROZEN]` · `[IMPL-CHOICE]` · `[EXP-REQUIRED]` · `[FUTURE]`

---

### Reconciliation Statement

This is the final revised PRD. It integrates the mandatory requirements set (camera→room→timetable context resolution, the explicit 10-minute attendance window containing a 2-minute active observation period, historical seat-grid intelligence as a specified — not deferred — V1 component with strictly contextual and never-primary weight, the consolidated role-permission matrix, full CCTV/camera-management and Live Camera specifications, and use-case traceability) into the existing frozen PRD v4.0. No architecture was redesigned. No alternative recognition strategy, camera strategy, or 4K requirement was introduced. Strategy D (temporal evidence gallery matching) remains the sole production recognition strategy. Where v4.0 already satisfied a mandatory requirement with more precision than the instruction set (e.g., the quality-weighted top-K aggregation algorithm, the 15+1 gallery, section-scoped search), the v4.0 implementation is preserved unchanged. Where v4.0 deferred a requirement to `[FUTURE]` that the mandatory requirements specify must exist as a V1 architectural component (historical seat-grid intelligence), the schema, pipeline hooks, and progressive-weighting behavior have been pulled into V1 scope, while the *production activation* of grid influence remains gated behind a data-sufficiency check — this is the least invasive way to reconcile "build it now" with "never let it operate as an identity mechanism before it has evidence to be trustworthy." No requirement has been removed, simplified into a vague generic statement, or replaced with a competing architecture.

---

## TABLE OF CONTENTS

| Part | Sections |
|---|---|
| Part I — Product Foundation | §1–§6 |
| Part II — Student Enrollment | §7–§9 |
| Part III — CCTV Attendance Engine | §10–§22 |
| Part IV — Attendance Session Lifecycle | §23–§26 |
| Part V — Database Architecture | §27–§30 |
| Part VI — Academic ERP Modules | §31–§40 |
| Part VII — Platform Infrastructure | §41–§50 |
| Part VIII — Role-Permission Matrix & Traceability | §51–§53 |
| Part IX — Validation & Delivery | §54–§60 |

---

# PART I — PRODUCT FOUNDATION

## §1. EXECUTIVE SUMMARY

The Smart Attendance & Academic ERP is a unified platform for Tier-3 schools and colleges that replaces manual, CSV-based academic administration with automated CCTV-based attendance and a full academic ERP covering assignments, marks, examinations, dropout risk, and multi-role academic management.

The system's primary engineering objective is automated identification of students from a fixed 1080p CCTV camera in a classroom of approximately 60–100 students. This is achieved through **Strategy D — Temporal Evidence Gallery Matching**: the system repeatedly observes each tracked student over a configurable **10-minute total attendance window**, containing a **2-minute active observation/evidence-collection period**, accumulates quality-filtered face embedding and facial geometry evidence across multiple independent observations, and finalizes identity only when sufficient consistent evidence has been collected. Students whose identity cannot be reliably determined enter a Pending Verification workflow for authorized faculty review rather than being silently misclassified.

The architecture is strictly **one camera per classroom**. Multiple classrooms have independent cameras, each resolving its own academic context through a fixed chain: **Camera → Room → Active Timetable Entry → Section → Subject → Faculty → Attendance Session**. There is no cross-camera identity fusion and no multi-camera classroom architecture.

Everything in the platform is built around a stable attendance engine. ERP features such as marks, assignments, and dropout prediction are layered on top of that foundation.

**Internal consistency guarantee:** This document has been verified to not accidentally introduce 4K camera requirements, multi-camera classroom architecture, per-iteration full-gallery recognition of already-confirmed students, single-frame attendance finalization, facial geometry or seat-grid position as a primary/standalone identity mechanism, silent biometric-gallery mutation, or any strategy other than Strategy D.

## §2. PROBLEM STATEMENT

Tier-3 educational institutions face three interconnected operational problems:

**Problem 1 — Attendance:** Manual roll-call consumes 5–10 minutes per class period, is susceptible to proxy attendance, and produces paper or spreadsheet records that cannot be queried or analyzed. Existing biometric systems (fingerprint, RFID card) require contact hardware at every seat or student cooperation at entry points, which fails with large class sizes and does not integrate with the academic record system.

**Problem 2 — Academic visibility:** Grade books, assignment records, marks sheets, and student performance data live in isolated notebooks, Excel files, or disconnected software. Faculty and administration have no holistic real-time view of which students are at academic risk until warning signs have accumulated to critical levels.

**Problem 3 — Dropout prediction:** Students who will eventually leave or fail can often be identified months in advance from attendance trends, marks patterns, and assignment completion rates. These signals exist but are never correlated because the data is siloed. Early intervention is therefore rare.

This platform solves all three by combining passive CCTV-based attendance — using the cameras already installed in most classrooms — with a unified academic ERP that surfaces risk indicators early enough to allow intervention.

## §3. GOALS

| ID | Goal |
|---|---|
| G1 | Automatically identify students from a fixed 1080p classroom CCTV with a very low false-positive rate |
| G2 | Build temporal evidence progressively across the 10-minute attendance window; never finalize from a single frame |
| G3 | Route uncertain identities to Pending Verification rather than guessing |
| G4 | Support timetable-driven automatic attendance sessions with manual fallback when CCTV fails |
| G5 | Centralize all attendance records in PostgreSQL, queryable by student / subject / section / semester / date |
| G6 | Deliver Student, Faculty, Class Teacher, HOD, and Principal portals with role-appropriate functionality |
| G7 | Generate actionable warnings for attendance and academic risk |
| G8 | Integrate dropout-risk prediction as a clearly-labeled decision-support tool for authorized roles |
| G9 | Provide a persistent chatbot across all portal pages without duplicating UI components |
| G10 | Support migration of historical CSV student data and manual attendance records |
| G11 | Reduce recognition computation progressively as students are confirmed, concentrating resources on unresolved tracks |
| G12 | Resolve every attendance observation's academic context dynamically through Camera → Room → Timetable → Section → Subject → Faculty, with no hard-coded room numbers or camera URLs in the recognition engine |
| G13 | Allow the recognition engine to become progressively more context-aware over time via historical seat-grid evidence, without that evidence ever independently creating an identity decision |

## §4. NON-GOALS

| ID | Non-Goal | Reason |
|---|---|---|
| NG1 | Multiple cameras per classroom | Architecture is single-camera; multi-camera adds cross-camera ReID complexity that is out of scope |
| NG2 | 4K camera requirement | Architecture is fixed at 1080p; hardware quality/placement is configurable within that constraint |
| NG3 | Super-resolution as a mandatory identity-recovery mechanism | SR can hallucinate biometric features; may be explored experimentally but is not on the production path |
| NG4 | Cross-camera re-identification | Depends on NG1 |
| NG5 | Real-time external streaming | Not required in V1 |
| NG6 | Online examination / proctoring | Separate product domain |
| NG7 | Fee management | Out of scope |
| NG8 | Library management | Out of scope |
| NG9 | Mobile application | V1 is web-based only |
| NG10 | Seat/grid position as primary or standalone identity mechanism | Supporting/contextual signal only — see §22 |
| NG11 | Separate vector database (Pinecone, Weaviate, etc.) | pgvector in PostgreSQL is sufficient at this scale |
| NG12 | Microservices architecture | Modular monolith is sufficient and easier to deploy in a Tier-3 institution |
| NG13 | Hard-coded room numbers or camera stream URLs inside the attendance/recognition engine | All camera→room→timetable resolution is database-driven (§10.2) |

## §5. USER ROLES AND PERMISSIONS

`[FROZEN]` — Four roles exist. HOD and Principal are role values on the faculty record, not separate entities. Class Teacher is a Faculty member with a section-scoped privilege flag, not a fifth role.

**Role definitions**

**Student** — Own profile, attendance view, assignments, timetable, marks, academic warnings. Read-only access to own data. No access to other students' data or to classroom CCTV.

**Faculty** — Assigned-subject attendance management, marks entry, assignment management, student monitoring for assigned sections, leave and swap requests, live-camera access limited to assigned classes/sections/sessions.

**Class Teacher** (Faculty + section flag) — All Faculty capabilities, plus section-wide roster, attendance, marks, assignment, and dropout-risk visibility; Pending Verification access for their section even when not the assigned subject faculty.

**HOD** — Department-wide oversight. Includes all Faculty capabilities for the department plus: faculty management, section management, classroom/camera management, exam scheduling, timetable management, leave/swap approvals, department analytics, dropout-risk overview, department-level live-camera access.

**Principal** — Institution-wide equivalents of HOD capabilities. Cross-department analytics, institution-level approvals, institution-wide live-camera access.

**Authorization rules** `[FROZEN]`

- Backend API enforces all role permissions. Frontend UI role-hiding is supplementary only.
- Faculty can modify attendance only for sessions assigned to them. Enforced at query level (`WHERE faculty_id = :current_user`), not only in UI.
- Biometric data (face embeddings, geometry features) is accessible to the AI pipeline service account and audit-authorized admins only. Not exposed in any student, faculty, or HOD API response.
- Family income and parental education data is accessible to HOD and Principal roles only.
- Dropout risk scores are visible to Faculty (own sections), Class Teacher, HOD, and Principal. Not to students.
- Pending Verification resolution is restricted to the faculty assigned to that session plus the class teacher and HOD.
- Live classroom CCTV access is restricted per §43.3 (role-scoped) and never available to students.
- Camera add/edit/enable/disable is restricted to HOD/Principal only.
- Audit logs are read-only to HOD and Principal. Write operations are system-only.

## §6. FUNCTIONAL REQUIREMENTS OVERVIEW

The system has two interlocked halves:

**Half A — CCTV Attendance Engine** (the primary technical challenge):

Student enrollment → face embedding + geometry gallery → camera resolves to room → timetable resolves room to active academic context → CCTV stream → YOLO person detection → ByteTrack tracking → face localization → quality gate → preprocessing → liveness check → embedding generation → section-scoped gallery matching → facial geometry secondary check → temporal evidence accumulation → historical seat-grid contextual check → progressive identity confirmation → Pending Verification for unresolved → manual fallback.

**Half B — Academic ERP:**

Timetable → assignments → marks → examinations → SGPA/CGPA → warnings → dropout risk → role-specific dashboards → persistent chatbot.

`[FROZEN]` Half B depends on Half A. No ERP feature is built before the attendance engine is stable and validated.

---

# PART II — STUDENT ENROLLMENT

## §7. STUDENT ENROLLMENT

### §7.1 Enrollment overview

Student enrollment is the process by which a student's biometric identity is captured and stored such that the CCTV attendance engine can later match live observations against it. The quality of enrollment directly determines the quality of CCTV recognition.

`[FROZEN]` — Enrollment produces a gallery of **15 individual face representations plus 1 representative (aggregate) representation** per student, stored in the `Students_Encoding` table, together with normalized facial-geometry features captured from the same frames.

Registration itself (basic academic and personal information, authentication) supports section assignment being initially `NULL`; the HOD/Principal assigns the student to a section afterward (§28, §29). Biometric enrollment is a separate step from academic registration and follows the flow below regardless of whether a section has yet been assigned.

### §7.2 Enrollment flow

```
Student navigates to signup
    ↓
Provides academic and personal details
(name, USN, department, section [nullable], date of birth, gender, contact, etc.)
    ↓
Uploads profile photograph
(for display only; not used as a biometric representation)
    ↓
Reads biometric data consent disclosure
[FROZEN — CONSENT GATE: no biometric capture may begin until
 consent_given_at is set in Master_Student]
    ↓
Accepts consent explicitly (checkbox + confirm)
    ↓
15-second guided face video recording begins
    ↓
Continuous lighting monitor shown to student during recording
    → If lighting is insufficient: display clear warning overlay
    → If lighting remains unacceptable: block submission; ask to retry
    ↓
Guided pose prompts appear on screen:
FRONT → LEFT → RIGHT → UP → DOWN (with timing guidance)
    ↓
Recording completes
    ↓
enrollment_session created (status: processing)
    ↓
Background enrollment pipeline runs (see §7.3)
    ↓
If sufficient quality: enrollment_session → COMPLETED
    Students_Encoding rows created (15 individual + 1 representative,
    each with embedding + geometry_features)
    Master_Student.enrollment_status → 'enrolled'
    ↓
If insufficient quality: enrollment_session → REJECTED
    Rejection reason stored
    Student notified with specific reason and retry instructions
```

### §7.3 Enrollment pipeline (background)

**Stage 1 — Frame extraction.** Extract frames at a configurable rate. Typically 3–5 fps from a 15-second video gives 45–75 candidate frames.

**Stage 2 — Per-frame quality filtering.**

| Check | Failure action |
|---|---|
| Exactly one face detected | Discard frame (multi-face = ambiguous) |
| Face pixel height ≥ minimum threshold | Discard frame |
| Blur score below maximum threshold | Discard frame |
| Illumination within acceptable range | Discard frame |
| Pose angle within acceptable range | Discard frame (extreme profile not useful) |
| Detection confidence above minimum | Discard frame |

**Stage 3 — Pose classification.** Estimate head pose (yaw/pitch) per quality candidate; classify into front, left, right, up, down, or unclassified. Require at least one accepted frame per primary pose category. `[FROZEN]` — The system must verify required poses were actually performed, not label five frontal frames as five different poses.

**Stage 4 — Diversity selection.** From quality candidates, select ~10 additional frames maximizing embedding-cosine diversity and variation in illumination/pose/expression.

**Stage 5 — Embedding and geometry extraction.** For each of the ~15 selected frames: align face using landmarks, generate face embedding via the configured recognition model, extract normalized facial-geometry features (§9), compute per-frame quality score.

**Stage 6 — Representative embedding generation.** Generate the 16th representation (see §8.3).

**Stage 7 — Quality validation.** Verify at least 5 pose-classified embeddings and at least N total embeddings meeting the minimum quality threshold exist. `[EXP-REQUIRED]` — N is determined by Experiment E3. Failing validation rejects enrollment with reason.

**Stage 8 — Storage.** Write all accepted representations to `Students_Encoding`. Mark `enrollment_session.status = 'completed'`. Delete enrollment video. Optionally write encrypted representative face crops per retention policy.

### §7.4 Raw video retention policy

`[FROZEN]` — The enrollment video is discarded after the pipeline completes successfully; not stored in the database or filesystem by default. A configurable number of representative face crops (not the video) may be retained in encrypted storage to support Pending Verification review, model-upgrade reprocessing, and manual audit. Retention is documented in the institution's data retention policy and consent disclosure.

### §7.5 Enrollment failure handling

| Failure reason | Student experience |
|---|---|
| Insufficient lighting | Warning during recording; asked to find better lighting and retry |
| Pose requirements not met | Told which pose(s) were not detected; asked to retry with specific guidance |
| Too few quality frames | Told video quality was insufficient; asked to retry |
| Multiple faces detected | Told to find a private location and retry |
| Recognition model error | Escalated to admin; student notified |

Each failure creates an `enrollment_session` record with `status = 'rejected'` and a human-readable `rejection_reason`. No hard retry limit in V1; admin can view repeated-failure patterns.

### §7.6 Re-enrollment

A student's appearance may change significantly. Re-enrollment creates a new enrollment session and, on success, marks all previous `Students_Encoding` rows for that student `is_active = FALSE`. Old rows are preserved for audit; only active rows are used in CCTV matching. `[FROZEN]` — Re-enrollment requires the student's authenticated session; admin/class-teacher approval may be required (configurable). Every re-enrollment is logged to `audit_log`.

## §8. THE 15+1 BIOMETRIC GALLERY ARCHITECTURE

### §8.1 Why 15 individual representations

`[FROZEN]` — A single frontal face embedding is insufficient for CCTV-based recognition because a fixed classroom camera sees students at various head angles, illumination changes across the day, and students have variable expression/glasses/appearance changes. The 15-embedding gallery covers the student's appearance envelope. `[EXP-REQUIRED]` — Whether 15 is optimal (vs. 8–10 or larger) is validated by Experiment E3.

### §8.2 Gallery matching strategy

`[FROZEN]` — During CCTV recognition, the live face embedding is compared individually against each of the student's active enrolled embeddings; the best (highest cosine similarity) individual match is that student's score. This is gallery (nearest-neighbor) matching, not embedding averaging at match time, because averaging poses in a hyperspherical embedding space can produce a vector that represents none of them well. `[EXP-REQUIRED]` — Confirmed by Experiment E3.

### §8.3 The representative embedding (16th representation)

`[FROZEN as product requirement]` `[EXP-REQUIRED for implementation method]` — Each enrolled student has a 16th stored representation (`is_representative = TRUE`, `pose_label = 'representative'`) intended as a compact appearance summary. It must NOT be a naive arithmetic average of the 15 embeddings. The correct method (quality-weighted centroid / highest-quality frame / K-means prototype / trained aggregator) is selected by Experiment E3 and recorded in `model_versions.notes`. Until validated, it is used as one additional gallery entry, not a privileged embedding.

### §8.4 Students_Encoding table (summary)

Full schema in §28.

| Field | Description |
|---|---|
| `usn` | Student identifier (FK to Master_Student) |
| `embedding` | 512-dimensional vector (pgvector); primary biometric signal |
| `geometry_features` | Normalized landmark geometry vector; secondary confirmation signal |
| `pose_label` | front / left / right / up / down / other / representative |
| `is_representative` | TRUE for the 16th aggregate representation |
| `quality_score` | 0.0–1.0; used in quality-weighted matching and representative generation |
| `model_version_id` | FK to model_versions; identifies which model generated this embedding |
| `is_active` | FALSE for superseded enrollments |
| `created_at` | Timestamp of generation |

## §9. FACIAL GEOMETRY SECONDARY EVIDENCE

### §9.1 Purpose and role

`[FROZEN as product requirement]` `[EXP-REQUIRED for weighting and effectiveness]` — In addition to face embeddings, the system captures a normalized facial-geometry representation from each enrollment frame — a second, complementary identity signal derived from spatial relationships between facial landmarks.

The hierarchy is absolute:

```
PRIMARY:    Face embedding similarity
SECONDARY:  Facial geometry similarity
STABILIZER: Temporal evidence accumulation
CONTEXTUAL: Historical seat-grid evidence (§22)
```

Facial geometry is NEVER used as the sole identity basis and NEVER overrides strong contradictory embedding evidence. It is a confirmation and tiebreaker signal.

### §9.2 What facial geometry represents

From the face detector's landmark output (typically 5 key points), compute normalized geometric features:

| Feature | Normalization |
|---|---|
| Inter-eye distance | Normalized by face bounding box width |
| Left eye center to nose tip | Normalized by face bounding box height |
| Right eye center to nose tip | Normalized by face bounding box height |
| Nose tip to mouth center | Normalized by face bounding box height |
| Mouth width (corner to corner) | Normalized by face bounding box width |
| Face aspect ratio | Height / Width |
| Left/right eye symmetry ratio | (left_eye_to_nose) / (right_eye_to_nose) |
| Eye-line to mouth-line ratio | Normalized by face height |

`[IMPL-CHOICE]` — The feature set may expand to more detailed landmark sets (68/106-point) if the detector supports them; dimensions must match `model_versions.geometry_dimensions`.

### §9.3 How facial geometry is used during CCTV recognition

After gallery embedding search returns the top-K candidates, the system computes a geometry consistency score per candidate:

```
live_geometry = extract from current CCTV face crop
for each candidate student C:
    enrolled_geometry = load from Students_Encoding WHERE usn = C.usn
    geometry_score[C] = similarity(live_geometry, enrolled_geometry)
    observation_confidence[C] = α × embedding_score[C] + β × geometry_score[C]
```

Where α ≫ β (embedding is primary). `[EXP-REQUIRED]` — α and β calibrated by Experiments E7 and E10. If E10 shows geometry adds noise rather than signal, β is set to 0 in configuration, no code change required.

### §9.4 Facial geometry for students with partial face coverings

For students who wear a niqab, mask, or other face covering:

- Face embeddings remain primary whenever sufficient facial information is visible.
- Facial geometry is computed from whatever landmarks are detected. If fewer than the minimum required landmarks are detected, geometry extraction is skipped for that observation (falls back to embedding-only evidence).
- `[FROZEN]` — The system NEVER claims to identify a student from geometry when the face is substantially covered. Partial evidence + temporal accumulation + section roster context leads to Pending Verification, not forced identification. This is a general capability requirement (readable landmarks remaining observable is sufficient for geometry to contribute as secondary evidence), and applies equally whether the covering arises from clothing, medical, or other circumstances.
- If an institution has a documented identification policy for covered-face students, this may be configured as a per-student flag in `Master_Student` that allows the Pending Verification queue to surface that student with a note about the policy. Faculty confirmation remains mandatory.
- Seat/grid evidence (§22) may eventually provide supporting context after sufficient historical data exists, but never as proof of identity.

### §9.5 Geometry stored per enrollment frame

Geometry features are stored alongside the embedding in the same `Students_Encoding` row. There is no separate geometry table.

---

# PART III — CCTV ATTENDANCE ENGINE

## §10. CCTV ARCHITECTURE OVERVIEW

`[FROZEN]` — **One fixed 1080p CCTV camera per classroom.** Single-camera architecture per classroom; multiple independent classroom cameras exist at the system level (e.g., Camera A → Room 101, Camera B → Room 102, Camera C → Room 103), each running its own independent pipeline. There is no cross-camera identity matching and no multi-camera fusion inside a single classroom's attendance engine.

The CCTV attendance engine is an independent, modular service. It:

- Receives a session context (`session_id`, `section_id`, classroom RTSP URL) from the Timetable Scheduler.
- Runs the full recognition pipeline for the duration of the attendance window.
- Maintains all evidence state in memory during the session.
- Writes finalized attendance decisions to the database at session finalization.
- Reports camera health heartbeats to `camera_health` throughout.

The engine exposes three operations to the scheduler: `start_session(session_id)`, `get_status(session_id)`, `finalize_session(session_id)`.

### §10.2 Camera → Room → Timetable → Attendance Context Resolution

`[FROZEN]` — The camera itself never determines the subject, section, or faculty. It only establishes the physical classroom source. Academic context is resolved dynamically, on every session activation, through:

```
Camera (classrooms.cctv_rtsp_url, fixed hardware installed in a room)
    ↓
Room (classrooms.id — the camera's classroom association)
    ↓
Active Timetable Entry (Timetable row matching classroom_id + day_of_week + current time)
    ↓
Section (Timetable.section_id)
    ↓
Subject (Timetable.subject_id)
    ↓
Faculty (Timetable.faculty_id, or class_swap.substitute_faculty_id if an approved swap exists)
    ↓
Attendance Session (created by the scheduler for this timetable_id + date)
```

**Worked example:**

```
Camera: CAM-ROOM-101
    ↓
Room: 101
    ↓
Current timetable: 10:00–11:00
    ↓
Section: 6A
    ↓
Subject: Machine Learning
    ↓
Faculty: Faculty X
    ↓
Attendance Session
```

The same physical camera remains installed in Room 101 while different subjects/sections rotate through that room across the day; the Timetable/Scheduler — not the camera — determines the active academic context at any given moment (§24).

`[FROZEN]` — Room numbers and camera stream URLs are NEVER hard-coded into the attendance engine. All resolution is performed via database lookups against `classrooms`, `Timetable`, and `Class_Section` (§27–§30). This satisfies NG13 and is verified as an acceptance criterion in §59.

### CCTV pipeline — complete conceptual flow

```
┌──────────────────────────────────────────────────────────────┐
│ Camera resolves to Room → Timetable resolves Room to active   │
│ Section/Subject/Faculty context (§10.2)                       │
└─────────────────────────┬────────────────────────────────────┘
                           │
┌──────────────────────────────────────────────────────────────┐
│ 1080p CCTV Camera (fixed, per classroom)                      │
│ RTSP stream → sampled at configurable FPS                     │
│ (NOT every frame — configurable sampling interval)            │
└─────────────────────────┬────────────────────────────────────┘
                           │ sampled frame
                           ▼
                [§11] YOLO Person Detection
                Output: person bounding boxes
                (persons, NOT student identities)
                           │
                           ▼
                [§11] Multi-Object Tracking (ByteTrack)
                Output: Track ID per person box
                (Track ID ≠ Student USN)
                           │
                           ▼
                [§12] Face Localization
                Input: person crop (not full frame)
                Output: face box + 5-point landmarks, or None
                           │
                           ▼
                [§13] Face Quality Gate
                Checks: pixel size, blur, illumination,
                pose angle, occlusion, confidence
                → DISCARD if fails; track continues
                           │ (usable face crops only)
                           ▼
                [§13] Face Preprocessing
                Alignment, resize, normalization
                (NO super-resolution on production path)
                           │
              ┌────────────┴────────────┐
              │                         │
              ▼                         ▼
     [§14] Liveness Check      [§15] Face Embedding
     Passive; parallel          AdaFace or equivalent
     to embedding                512-d vector
              │                         │
              └────────────┬────────────┘
                            │ (embedding + liveness_ok)
                            ▼
              [§16] Section-Scoped Gallery Search
              Compare against section's active
              Students_Encoding rows only
              Output: top-K (USN, embedding_score)
                            │
                            ▼
              [§9] Facial Geometry Comparison
              Compute geometry_score for top candidates
              Combined: α×embedding + β×geometry
                            │
                            ▼
              [§17] Temporal Evidence Accumulation
              Per-track quality-weighted evidence update
                            │
                            ▼
              [§22] Historical Seat-Grid Contextual Check
              Adjusts confidence only for already-plausible
              candidates; cannot create a candidate alone
                            │
                            ▼
              Track state machine update
              ┌───────────┼───────────┐
              ▼            ▼            ▼
         CONFIRMED    CANDIDATE    UNRESOLVED
              │            │            │
        [§17.5]         retry       continue
        Lightweight      next       observing
        monitoring     interval
              │            │            │
              └───────────┬───────────┘
                           │ [at attendance window end]
                           ▼
              [§20] Final Decision + Finalization
              CONFIRMED → Attendance_Record: present
              CANDIDATE/UNRESOLVED → pending_verification
                           │
                           ▼
              [§20] Pending Verification Queue
              Faculty review → identity confirm or unresolvable
                           │
                           ▼
              Attendance_Session: FINALIZED
```

## §11. YOLO PERSON DETECTION AND TRACKING

### §11.1 YOLO's role (what it does and does not do)

`[FROZEN]`

YOLO is responsible for: (1) detecting person presence in each sampled frame, (2) producing person-level bounding boxes with confidence scores, (3) working with the tracker to maintain bounding-box continuity across frames.

YOLO does NOT identify which student a person is, locate/detect faces (that is face localization, §12), prove liveness (§14), or assign attendance records. YOLO/person detection is part of the finalized pipeline but is not itself the identity mechanism.

`[IMPL-CHOICE]` — YOLOv8-s or equivalent YOLO11-class model; selected by Experiment E9 based on detection recall vs. inference speed.

### §11.2 Track ID — the fundamental concept

`[FROZEN]`

The multi-object tracker (ByteTrack, primary) assigns a Track ID to each detected person and maintains it across frames as long as the person is visible. The Track ID is a temporary, session-scoped identifier.

**Track ID ≠ Student USN.** Track 17 means "the same physical person observed in bounding box region X in frame F continues to be tracked" — the tracker does not know the person's name. The recognition engine assigns a USN to a Track ID only after sufficient evidence accumulates.

- Evidence accumulation state is keyed by `track_id`.
- USN assignment is a conclusion of the evidence engine, not an input to it.
- If a track is lost (occlusion) and a new track is created for the same physical person on re-appearance, the new track starts with zero evidence — identity must be re-established from evidence, never assumed from the previous track's conclusion.

The system tracks detected persons to maintain continuity of the same physical individual across observations; every frame is not treated as an entirely new person.

`[EXP-REQUIRED]` — ByteTrack vs. BoT-SORT track-ID stability validated by Experiment E9.

### §11.3 Frame sampling

`[FROZEN]` — The system does NOT process every CCTV frame. Processing 30 fps × 60+ students × N classrooms simultaneously is computationally infeasible. The attendance engine samples frames at a configurable interval (e.g., one frame every 2–3 seconds per track). Between samples, the tracker continues following each person via interpolation/IoU, maintaining Track IDs without running expensive recognition.

`[EXP-REQUIRED]` — Optimal sampling interval calibrated by Experiment E12.

## §12. FACE LOCALIZATION

`[FROZEN]` — Face detection runs inside the person bounding box, not on the raw full frame.

### §12.1 Why two-stage detection

Running a face detector over the full 1080p frame with 60+ seated students produces many small, occluded, or misdetected candidates. Detecting within each tracked person's box constrains the search to one person at a time, eliminates false detections from neighboring students, produces cleaner crops, and separates person-localization from face-localization so each can be optimized independently.

### §12.2 Implementation

For each tracked person box: (1) crop the person region — for a seated student, the upper 50–65% of the box (configurable) — (2) run the face detector (SCRFD, primary) on the crop, (3) if found, extract face bbox (original frame coordinates), 5-point landmarks, detection confidence, (4) if not found, this track produces no observation this interval and continues at the next.

`[EXP-REQUIRED]` — SCRFD vs. RetinaFace vs. alternatives validated by Experiment E6.

## §13. FACE QUALITY GATE AND PREPROCESSING

### §13.1 The quality gate

`[FROZEN]` — Mandatory. No face observation bypasses it. Forcing poor-quality observations through recognition contaminates temporal evidence and increases false-positive risk. Before any face observation is compared against the biometric gallery, the pipeline evaluates: `QualityResult(score: float, is_usable: bool, flags: dict)`.

| Quality check | Metric | Failure behavior |
|---|---|---|
| Face pixel height | Bounding-box height in pixels | Discard if below configured minimum |
| Blur | Laplacian variance or equivalent | Discard if below sharpness threshold |
| Illumination | Mean/std of pixel intensity | Discard if too dark, too bright, or saturated |
| Pose angle | Yaw/pitch from landmark geometry | Discard if yaw > ±40° or pitch > ±30° (configurable) |
| Occlusion | Proportion of landmarks detected | Discard if below minimum landmark coverage |
| Detection confidence | Face detector confidence score | Discard if below minimum |
| Multi-face in crop | Second face detected within person crop | Discard (ambiguous crop) |

`[EXP-REQUIRED]` — Threshold values calibrated by Experiments E1, E2, E6.

Discarding an observation for a sample interval does not discard the track — the track continues to be monitored and re-sampled at the next interval. The design goal is **good observation → preprocess → compare**, never **every frame → compare**, both for efficiency and recognition reliability.

### §13.2 Preprocessing pipeline

```
Quality-passing face crop
    ↓
Landmark-based alignment (normalize scale, rotation, position)
    ↓
Resize to model input dimensions (typically 112×112)
    ↓
Illumination normalization
    ↓
Controlled denoising [IMPL-CHOICE, EXP-REQUIRED]
    ↓
Preprocessed face crop → embedding generation
```

`[FROZEN]` — Super-resolution is NOT on the production recognition path. A SR-upscaled face may produce a plausible-looking but biometrically unreliable embedding — a more dangerous failure mode than Pending Verification. SR may be explored experimentally (E6) but never incorporated into production logic unless it shows measurable, reproducible accuracy improvement with verified zero increase in false-positive rate.

## §14. LIVENESS / REAL-PERSON EVIDENCE

`[FROZEN]`

### §14.1 What liveness means in this context

The engine must distinguish a real seated student from a photograph, a phone/tablet screen showing a student's image, or a pre-recorded video replay. YOLO and ByteTrack detect and track person-*shaped* objects — a printed photo propped on a desk is a person-shaped object to YOLO. Liveness evidence distinguishes real students from such spoofing.

`[FROZEN]` — YOLO tracking alone does NOT constitute liveness evidence; liveness is assessed separately as part of observation validation. The system must not make attendance decisions from a single isolated image, and must distinguish person detection, track continuity, face observation, identity recognition, and attendance confirmation as separate stages — a single face match never automatically becomes final attendance.

### §14.2 Passive liveness for CCTV

- **Track-level temporal consistency:** a real seated student produces continuous bounding-box positions with natural micro-movements; a static propped photo produces an unnaturally static box. Tracker motion statistics provide a weak but nonzero liveness signal.
- **Passive anti-spoofing model:** a lightweight texture/frequency-based model (e.g., MiniFASNet-class) detects reflection artifacts, moiré patterns, and frequency-domain signatures of printed/digital reproductions.

`[EXP-REQUIRED]` — Effectiveness validated by Experiment E8. Until validated, the liveness gate should be lenient (high recall, tolerating some false-pass), relying on temporal evidence accumulation to suppress single spoofed observations.

### §14.3 Liveness failure handling

A failed observation is discarded from evidence accumulation and logged; the track is NOT transitioned to failed/absent and continues to be monitored. Consistent liveness failure across a configurable number of consecutive observations escalates the track to Pending Verification with a "repeated liveness failures" flag.

### §14.4 Active liveness during enrollment

Guided head-turn instructions (front→left→right→up→down) constitute an active liveness challenge during enrollment; the pipeline verifies pose transitions occurred in temporal response to prompts, and randomized prompt sequencing reduces replay-attack viability.

## §15. FACE EMBEDDING GENERATION

### §15.1 Embedding model

`[IMPL-CHOICE, EXP-REQUIRED]` — AdaFace (primary candidate) or ArcFace (baseline). AdaFace's quality-adaptive margin was designed to improve recognition of low-quality faces, relevant given CCTV face quality. `[EXP-REQUIRED]` — Selected by Experiment E2.

### §15.2 Embedding output

512-dimensional normalized embedding vector per preprocessed crop, tagged with `model_version_id`. Gallery and live embeddings must share model version for valid comparison.

### §15.3 Model version discipline

`[FROZEN]` — Every embedding (enrolled or live) is associated with a specific `model_version_id`. Gallery search always scopes to the current live model version. Model upgrades require gallery regeneration (re-enrollment or batch reprocessing of retained crops) before production cutover.

## §16. SECTION-SCOPED GALLERY SEARCH

`[FROZEN]`

### §16.1 Why section-scoped

Recognition compares the live face embedding only against students enrolled in the active session's section — the recognition engine uses the resolved academic context (§10.2) to restrict candidate matching to the relevant student population, never blindly against the whole institution. For a 60-student section with 16 embeddings each, that is 960 vectors, not thousands across the institution.

Benefits: **accuracy** (no false matches from other sections), **speed** (sub-millisecond brute-force cosine search at this scale), **privacy** (biometric data only accessed in the context of the student's own section's session). No cross-section identity matching is introduced.

### §16.2 Gallery query

```sql
-- Section-scoped gallery search for a given live embedding
SELECT usn, embedding, geometry_features, pose_label, quality_score
FROM Students_Encoding
WHERE usn IN (
    SELECT usn FROM section_enrollments
    WHERE section_id = :session_section_id
      AND valid_to IS NULL  -- currently enrolled
)
AND model_version_id = :current_model_version_id
AND is_active = TRUE;
```

### §16.3 pgvector

`[IMPL-CHOICE]` — pgvector extension; native `vector(512)` type and cosine distance operator (`<=>`). At ~960 vectors per section search, brute-force comparison is fast enough; HNSW indexing is not required until scale demands it.

## §17. TEMPORAL EVIDENCE ACCUMULATION — STRATEGY D

This is the central engine of the attendance system.

### §17.1 Per-track evidence state

For each active Track ID, the evidence engine maintains state in memory (not PostgreSQL) during the session:

```python
TrackEvidence {
    # Identity
    track_id: int
    session_id: int

    # State machine
    status: Enum[
        UNRESOLVED, OBSERVING, CANDIDATE,
        CONFIRMED, PENDING_VERIFICATION, UNRESOLVABLE
    ]

    # Candidate evidence
    candidate_scores: Dict[USN → List[float]]        # quality-weighted combined scores
    leading_candidate_usn: str | None
    leading_candidate_score: float

    # Observation history
    observation_count: int
    observation_timestamps: List[datetime]
    liveness_ok_count: int
    liveness_fail_count: int

    # Contradiction tracking
    candidate_flip_count: int
    last_flip_at: datetime | None

    # Quality tracking
    quality_scores: List[float]
    best_quality_score: float

    # Seat-grid context (§22)
    grid_position: (row, col) | None
    grid_context_score: Dict[USN → float]

    # For Pending Verification
    best_frame_refs: List[str]                        # up to 4 highest-quality crop refs
    geometry_scores: Dict[USN → List[float]]

    # Timestamps
    first_observed_at: datetime
    last_updated_at: datetime
    confirmed_at: datetime | None
}
```

### §17.2 Evidence update algorithm

Called on every usable, liveness-checked observation:

```
Given:
observation = (embedding, geometry, quality_score, liveness_ok,
               grid_row, grid_col, candidates_from_gallery)

Step 1: Liveness gate
    If liveness_ok is False:
        → log liveness failure; increment liveness_fail_count; return

Step 2: Quality-weighted combined score per candidate
    For each candidate (USN, embedding_score) in top-K:
        geometry_score = compute_geometry_similarity(
            live_geometry, enrolled_geometry[USN])
        grid_context_score = compute_grid_context_score(
            USN, grid_row, grid_col)   # §22; may be 0.0 if unweighted
        combined = α × embedding_score + β × geometry_score
                   + γ × grid_context_score
        # γ (grid weight) starts at ~0 and only becomes nonzero once
        # a candidate is already plausible from α/β evidence — see §22.2
        quality_weighted = combined × quality_score
        candidate_scores[USN].append(quality_weighted)
        geometry_scores[USN].append(geometry_score)

Step 3: Aggregate per-candidate evidence
    For each USN in candidate_scores:
        top_k = top_K_values(candidate_scores[USN], K=configured_K)
        aggregated_score[USN] = mean(top_k)

Step 4: Update leading candidate
    new_leading = argmax(aggregated_score)
    If new_leading != leading_candidate_usn AND leading_candidate_usn is not None:
        candidate_flip_count += 1
        last_flip_at = now()
    leading_candidate_usn = new_leading
    leading_candidate_score = aggregated_score[new_leading]

Step 5: Update metadata
    observation_count += 1
    quality_scores.append(quality_score)
    best_quality_score = max(best_quality_score, quality_score)
    update best_frame_refs if this observation has a high quality_score
    update grid_position with this observation's (row, col)

Step 6: State machine transition
    If candidate_flip_count > CONTRADICTION_THRESHOLD:
        → status = PENDING_VERIFICATION; return

    If leading_candidate_score ≥ HIGH_THRESHOLD
       AND observation_count ≥ MIN_CONFIRMED_OBSERVATIONS
       AND candidate_flip_count ≤ CONTRADICTION_THRESHOLD:
        → status = CONFIRMED
        → confirmed_usn = leading_candidate_usn
        → confirmed_at = now()
        → return [transition to lightweight monitoring, §17.5]

    If leading_candidate_score ≥ LOW_THRESHOLD:
        → status = CANDIDATE
    Else:
        → status = OBSERVING (if observation_count > 0) or UNRESOLVED
```

`[EXP-REQUIRED]` — α, β, γ, K, `HIGH_THRESHOLD`, `LOW_THRESHOLD`, `MIN_CONFIRMED_OBSERVATIONS`, `CONTRADICTION_THRESHOLD` calibrated by Experiments E3b, E7, E10, and E11 (grid weighting, §22).

### §17.3 Single anomalous observation resistance

`[FROZEN]` — A single high-confidence anomalous observation must not override accumulated contradictory evidence. The mean-of-top-K aggregation naturally resists outliers; `candidate_flip_count` detects leading-candidate instability; `MIN_CONFIRMED_OBSERVATIONS` prevents confirmation from too few frames. This is the fundamental reason for temporal evidence accumulation over single-frame classification.

### §17.4 Iterative shrinking candidate pool

`[FROZEN]` — The primary performance optimization of Strategy D. At each sample interval, the recognition engine only runs full recognition (embedding generation + gallery search) on tracks in `UNRESOLVED`, `OBSERVING`, or `CANDIDATE` status. `CONFIRMED` tracks receive lightweight monitoring only (§17.5). YOLO/ByteTrack continue running for all tracks on every sampled frame — inexpensive compared to embedding generation and gallery search. Recognition computation therefore decreases progressively as the session proceeds.

### §17.5 Confirmed track lightweight monitoring

`[FROZEN]` — CONFIRMED does not mean ignored.

- Full gallery search stops for that track.
- YOLO/ByteTrack continues to track the bounding box.
- At a reduced sampling rate (configurable, e.g., every 30 seconds), the system captures a face **quality check only** (no embedding generation) — i.e., identity comparison stops, but physical presence/liveness monitoring does not necessarily stop.
- If the quality check suggests a substantially different appearance (e.g., a different person now sits in the confirmed student's seat), the track reopens to `CANDIDATE` for re-verification.
- If the track is lost (person leaves frame), the confirmed status is preserved — the student was confirmed present for the portion of the session they were visible. Track loss after confirmation is timestamped.

```
FULL RECOGNITION
    ↓
CONFIRMED
    ↓
LIGHTWEIGHT MONITORING (periodic quality spot-check; presence/liveness only)
    ↓
If contradiction detected: reopen to CANDIDATE
```

### §17.6 Track status summary

| Status | Meaning | Recognition action |
|---|---|---|
| UNRESOLVED | Track exists but no usable observations yet | Attempt face detection on next interval; no gallery search until first quality observation |
| OBSERVING | Has usable observations; no clear leading candidate yet | Full recognition on each interval |
| CANDIDATE | Has a leading candidate but below `HIGH_THRESHOLD` or insufficient observations | Full recognition on each interval; priority |
| CONFIRMED | Sufficient consistent evidence; identity assigned | Lightweight monitoring only |
| PENDING_VERIFICATION | Contradictory evidence or ambiguous | Stop recognition; save best frames; queue for faculty |
| UNRESOLVABLE | Manually flagged by faculty as unidentifiable | Terminal; recorded as unresolved |

## §18. THE ATTENDANCE WINDOW: 10 MINUTES TOTAL, WITH A 2-MINUTE ACTIVE OBSERVATION PERIOD

`[FROZEN]` — The attendance session provides a **total attendance window of 10 minutes**. This is the complete operational attendance period associated with the session — not a 2-minute window. Within that 10-minute window, the recognition engine performs its **active observation / evidence-collection period for approximately 2 minutes**. The 2-minute period is a phase *within* the 10-minute window, not the entire session, and must never be documented or implemented as "attendance happens for 2 minutes."

The session distinguishes the following stages explicitly:

```
session_start
    ↓
ATTENDANCE WINDOW OPENS  (total duration: 10 minutes, configurable default)
    ↓
observation_start  (intensive evidence-collection phase begins)
    ↓
OBSERVATION PERIOD  (~2 minutes, configurable default, within the 10-minute window)
    - CCTV stream continuously sampled
    - Every detected track observed at the configured sampling interval
    - Evidence accumulates per track (§17)
    - No attendance records are written yet
    - Fast-confirming students (clear frontal view, high-quality face) may
      reach CONFIRMED status early; harder-to-see students accumulate more slowly
    ↓
observation_completion  (intensive phase ends)
    ↓
CONTINUED OBSERVATION  (remainder of the 10-minute window)
    - Recognition continues for unresolved/candidate tracks (§17.4)
    - Confirmed tracks remain in lightweight monitoring (§17.5)
    - Late arrivals within the window continue to create/extend tracks
    ↓
Evidence window closes at the configured end of the 10-minute window
    ↓
Pending Verification  (tracks still OBSERVING/CANDIDATE/UNRESOLVED, or flagged
                        by contradiction/liveness thresholds, route here — §20)
    ↓
final attendance state  (Attendance_Record: present / pending_verification /
                          absent, written at session finalization — §20, §23)
```

**What the window is NOT:**

- It is not "capture one image per student and then wait 10 minutes."
- It is not "sample one frame at the 2-minute mark and stop."
- It is not a fixed-duration block after which all decisions are made with no further observation.
- It is never simplified to "attendance happens for 2 minutes" — the 2-minute figure describes only the intensive observation phase inside the larger 10-minute attendance window.

**Configurable parameters** (all institution-configurable; the values below are the default recommendation, not hardcoded constants):

| Parameter | Default intent |
|---|---|
| `attendance_window_total_minutes` | **10 minutes** — the complete attendance window |
| `attendance_window_start_offset_minutes` | 0 (start at period start) |
| `intensive_observation_duration_minutes` | **2 minutes** — the active observation/evidence-collection phase within the 10-minute window |
| `continued_observation_duration_minutes` | Remainder of the 10-minute window after the intensive phase |
| `sampling_interval_seconds` | How often to sample per track |
| `finalization_buffer_minutes` | Grace period between evidence-window close and session lock |

Default sequencing: (1) Session becomes ACTIVE at period start. (2) Intensive observation phase runs for ~2 minutes: all tracks processed at the configured sampling interval. (3) Continued observation phase runs for the remainder of the 10-minute window: recognition continues for unresolved/candidate tracks; confirmed tracks remain in lightweight monitoring. (4) Evidence window closes at the 10-minute mark. (5) Finalization buffer for last-minute late arrivals. (6) Session FINALIZED: attendance records written; PV queue surfaced to faculty.

## §19. ITERATIVE RECOGNITION AND SHRINKING CANDIDATE POOL

`[FROZEN]` — This section formalizes the iterative, multi-observation recognition model referenced in §17.4. An "iteration" means another observation/evidence-collection pass over the active classroom scene and tracks — not "take one image and compare against all students once, then stop."

### §19.1 The iteration model

At each sample interval during the observation period, the recognition engine processes one sample frame for each track in the non-confirmed pool. This constitutes one iteration.

**Worked example (60 expected students, roster resolved per §21):**

```
SESSION START
────────────────────────────────────────────────────
Tracks created: 60
Status distribution:
    UNRESOLVED: 0
    OBSERVING:  60 (all tracks being observed, no evidence yet)
    CANDIDATE:  0
    CONFIRMED:  0
Tracks requiring full recognition: 60

AFTER INTERVAL 1 (T+30s, for example)
────────────────────────────────────────────────────
45 tracks → quality face crops obtained and processed
15 tracks → no usable face crop this interval
            (back row, heads turned, occluded, bad lighting angle)

Of the 45 quality observations:
    20 tracks → aggregated score ≥ HIGH_THRESHOLD, obs_count ≥ min
                → status: CONFIRMED (transition to lightweight monitoring)
    25 tracks → CANDIDATE or OBSERVING (evidence accumulating but not yet sufficient)

Status after interval 1:
    CONFIRMED:          20  (exit full recognition)
    CANDIDATE/OBSERVING: 40  (25 with some evidence + 15 with none)
Tracks requiring full recognition: 40   ← reduced by 33%

AFTER INTERVAL 2 (T+60s)
────────────────────────────────────────────────────
Process the 40 remaining tracks
    8 more tracks   → CONFIRMED
    2 of the 15 previously unresolved → now have detectable faces → OBSERVING

Status after interval 2:
    CONFIRMED: 28
    CANDIDATE/OBSERVING: 32
Tracks requiring full recognition: 32

AFTER INTERVAL 3 (T+90s)
────────────────────────────────────────────────────
Process 32 tracks
    8 more → CONFIRMED
Status:
    CONFIRMED: 36
    CANDIDATE/OBSERVING: 24
Tracks requiring full recognition: 24

...continuing through the observation window (2-minute intensive phase,
then continued observation for the remainder of the 10-minute window)...

END OF EVIDENCE WINDOW (example final state)
────────────────────────────────────────────────────
CONFIRMED:              51
PENDING_VERIFICATION:    6  (contradictory evidence or borderline confidence)
UNRESOLVED:              3  (never produced a usable face observation)

Expected section strength: 60
Present (confirmed): 51
Pending Verification: 9 (6 + 3 → both PV categories)
Reported to faculty for reconciliation.
```

The exact numbers are illustrative. The invariant principle: recognition computation concentrates on the unresolved set, which shrinks over time; the system does not treat "find 60 people" as the CV problem — it attempts to establish which enrolled students from the expected roster (§21) are present.

### §19.2 The rule about not recognizing confirmed students repeatedly

`[FROZEN]` — The system must not run full gallery search on every track at every interval, regardless of confirmation status. Violating this rule wastes GPU compute on already-confirmed students (with no accuracy benefit) and prevents scaling to realistic classroom sizes. The correct architecture maintains a `confirmed_tracks` set and a `pending_tracks` set. Only `pending_tracks` undergo full recognition; `confirmed_tracks` receive periodic lightweight spot-checks only (§17.5). Later iterations primarily attempt to resolve the remaining unresolved students while maintaining necessary tracking/presence evidence for those already confirmed.

## §20. PENDING VERIFICATION

### §20.1 When a track enters Pending Verification

- `candidate_flip_count > CONTRADICTION_THRESHOLD` (contradictory evidence).
- The attendance window ends and the track is still in `OBSERVING`, `CANDIDATE`, or `UNRESOLVED` status.
- Liveness failures exceed the configured threshold.
- Track evidence is manually flagged by the system.

PENDING_VERIFICATION is not a failure state — it is the correct, designed response to insufficient or ambiguous evidence.

### §20.2 What is saved for faculty review

For each PV track: up to 4 highest-quality face crops (encrypted storage reference); accumulated evidence summary (leading candidate USN if any, aggregated score, observation count, liveness pass/fail counts, geometry scores, grid context if used); the full section roster for the session; expected section strength and current confirmed/absent counts; session timestamp and period information.

### §20.3 Faculty review interface

Faculty sees the saved face crops, the system's top-3 candidate suggestions labeled "system suggestions only — confirmation required," the section roster, and the expected-strength summary.

**Faculty actions available:**

- **Identify:** Select the student from the roster. Requires explicit confirmation click. Creates an `attendance_corrections` record and updates `Attendance_Record` status to `present`.
- **Mark Absent:** Confirm the unresolved person is absent or not a student from this section. Creates a correction record with `status = absent`.
- **Unresolvable:** The face crops do not provide sufficient information. Terminal status; `pending_verification_reviews.resolution_type = 'unresolvable'`.

`[FROZEN]` — The system NEVER forces faculty to choose an identity; "Unresolvable" is always valid.

`[FROZEN]` — Every PV review is recorded in `pending_verification_reviews`: what crops were shown, what candidates were listed with what scores, who reviewed, when, and what was decided. This is the audit trail for the most human-judgment-sensitive part of the process.

**Human-confirmed evidence and the biometric gallery:** `[FROZEN]` — When faculty confirms an identity in Pending Verification, the system may retain the confirmed identity, face observation, facial geometry, grid position, session, date/time, and track information as high-quality labelled historical evidence, improving future contextual confidence (§22.5). Faculty confirmation MUST NOT silently modify the biometric gallery. The student's `Students_Encoding` rows may only be modified through the explicit enrollment / re-enrollment / model-update process (§7.6, §51). This information may improve future historical seat-grid context but never becomes an enrollment embedding.

### §20.4 PV effect on attendance statistics

While `Attendance_Record.status = 'pending_verification'`, the student is counted in neither Present nor Absent totals; attendance percentage is calculated over finalized records only; dashboards show "N sessions pending faculty review" explicitly; attendance warnings (§37) are not triggered for sessions still in PV. After faculty resolution, the record updates and statistics refresh.

## §21. CLASS STRENGTH CONSTRAINT

`[FROZEN]`

Each `Class_Section` has an `expected_strength` field — the number of students enrolled in the section, sourced from the active section/enrollment/timetable context. The recognition system is not expected to "find N people" blindly; it attempts to establish which enrolled students from that expected roster are present.

At the end of each session:

```
confirmed_present    = count(Attendance_Record WHERE status='present')
pending_verification = count(Attendance_Record WHERE status='pending_verification')
confirmed_absent     = count(Attendance_Record WHERE status='absent')
unresolved           = expected_strength - (confirmed_present + pending_verification + confirmed_absent)
discrepancy          = expected_strength - total_records_created
```

Discrepancy and unresolved counts are surfaced in the faculty dashboard and session summary; `discrepancy > 0` should not occur if the session was created correctly with all enrolled students' records initialized.

`[FROZEN]` — "Not detected" does NOT automatically mean "absent." The section roster narrows the candidate space for Pending Verification resolution; it is not proof of absence. Final absent/present determination comes only from: (1) AI confirmation (CONFIRMED status), (2) faculty confirmation in PV review, (3) manual attendance entry (CCTV failure fallback).

## §22. HISTORICAL SEAT-GRID INTELLIGENCE

This section specifies the historical seat-grid evidence layer as a V1 architectural component of Strategy D — its schema and pipeline hooks are built now, and its influence is activated progressively rather than deferred to a future release. Its role is strictly contextual, exactly as in the CCTV liveness/geometry hierarchy: it can strengthen an already-plausible candidate; it can never create one.

### §22.1 Configurable classroom grid

`[FROZEN]` — Each classroom's CCTV view has a configurable spatial grid, owned by the specific `classroom`/camera record because different camera positions and fields of view have different geometry.

- Default: **3×3** for smaller classrooms.
- Configurable: **5×5** or another institution-appropriate size for larger classrooms.

Every sufficiently tracked student observation records an approximate grid position (example: 5×5 grid, student position = row 2, column 2). The grid position is contextual information; it is NOT an identity mechanism by itself.

### §22.2 Grid must never identify a student by itself

`[FROZEN]` — The system NEVER implements:

```
Grid (2,2) → USN001                      ← FORBIDDEN
```

Instead, identity is always the combined output of:

```
Face embedding evidence
    + Facial geometry
    + Temporal consistency
    + Historical grid context
    ↓
Combined confidence
```

If strong biometric evidence identifies a *different* student in the same grid location, biometric evidence takes precedence. Grid position may only strengthen or weaken an already-plausible identity candidate (i.e., a candidate that embedding/geometry evidence has already proposed) — it must NOT generate an identity candidate solely because of location. This is enforced structurally in §17.2 Step 2: `grid_context_score` is only ever added to a candidate that already appears in the gallery's top-K embedding matches; the grid layer is never queried independently to produce a candidate list.

### §22.3 Probabilistic position history — never a permanent seat lock

`[FROZEN]` — The system does NOT permanently map Student → Grid Cell. It maintains a probabilistic, history-based distribution per student per classroom/section context, e.g.:

```
USN001:
    Grid (2,2) → 60%
    Grid (2,3) → 25%
    Grid (1,2) → 10%
    Other      →  5%
```

The exact representation follows the existing database architecture (§28, `seat_grid_history` table); the conceptual requirement is that student position history is adaptive. If a student consistently changes seats, the historical distribution adapts — the system never permanently locks a student to their initial seat.

### §22.4 Learning historical positions from reliable evidence only

`[FROZEN]` — Historical grid information is learned only from sufficiently reliable identity observations (`CONFIRMED` status, or faculty-confirmed PV resolutions — never from `CANDIDATE`/`UNRESOLVED` tracks). Example:

```
Day 1: USN001 confidently identified, Grid = (2,2)
Day 2: USN001 confidently identified, Grid = (2,2)
Day 3: USN001 confidently identified, Grid = (2,2)
```

The system can then learn that USN001 has historically appeared frequently in grid (2,2). Future ambiguous observations may use this as an additional contextual signal, subject to §22.2's constraint.

### §22.5 Progressive intelligence and data-sufficiency gating

`[FROZEN]` — The system becomes progressively more context-aware over time, but historical context must never become the primary identity mechanism.

- **During initial sessions:** historical seat information has low (or zero) influence; face embeddings remain primary; facial geometry provides secondary confirmation; temporal evidence accumulates; human-confirmed Pending Verification decisions establish reliable historical evidence (§20.3).
- **After repeated reliable sessions:** historical position probabilities become more useful; repeated positional patterns may influence ambiguous-candidate confidence (γ in §17.2 becomes nonzero); the system adapts to changed seating patterns; historical evidence becomes more informative.

`[IMPL-CHOICE]` — The specific data-sufficiency threshold that gates γ moving off zero (minimum number of reliably-confirmed sessions per classroom/section) is an implementation parameter validated alongside Experiment E11 (§54), analogous to how β (geometry weight) is validated by E7. Until that threshold is met for a given classroom/section, γ = 0 and the grid layer is present in the schema and pipeline but contributes no score.

### §22.6 Partial face coverings

Grid/seat context may eventually provide supporting context for students with partial face coverings (§9.4) after sufficient historical data exists, but never as proof of identity — the same invariant as §22.2 applies without exception.

### §22.7 Invariant summary

- Seat/grid position NEVER independently constitutes attendance evidence.
- Seat/grid position NEVER overrides contradictory facial embedding evidence.
- Seat/grid position NEVER marks a student present without facial evidence confirming it.
- Grid position's role is to strengthen or weaken an already-proposed candidate; it never proposes one on its own.

---

# PART IV — ATTENDANCE SESSION LIFECYCLE

## §23. ATTENDANCE SESSION LIFECYCLE

### §23.1 Session as the fundamental unit

`[FROZEN]` — Every class occurrence is represented as exactly one `Attendance_Session` row, representing one timetable entry on one specific date. One session contains one `Attendance_Record` per enrolled student in the section. The attendance record's status transitions from `pending_verification` (initial, created when the session becomes ACTIVE) to `present`, `absent`, or remains `pending_verification` for faculty review.

### §23.2 Session state machine

```
SCHEDULED
    │
    │ Scheduler detects period start
    ▼
ACTIVE ──→ camera_failure_detected = TRUE
    │        → faculty notified
    │        → manual fallback available
    │ Evidence window (10-minute attendance window, §18) completes + buffer
    │
    ┌───────────────┴───────────────┐
    ▼                                ▼
FINALIZED                        CANCELLED
(normal completion)              (leave/holiday/HOD approval/
                                   total CCTV failure with no
                                   manual fallback)
```

### §23.3 Session creation (idempotent)

`[FROZEN]` — Session creation must be idempotent; a scheduler restart must not create a duplicate session for an already-created session. `UNIQUE(timetable_id, date)` is the hard database-level guarantee; application logic is supplementary.

```sql
INSERT INTO Attendance_Session
    (timetable_id, date, section_id, subject_id, faculty_id,
     classroom_id, period_number, start_time, status, ...)
VALUES (...)
ON CONFLICT (timetable_id, date) DO NOTHING;
```

On scheduler startup, the scheduler checks for any session with `status = 'active'` and `date = today`. If found and the period's time window is still open, it resumes the CCTV pipeline for that session. If the window has passed, it finalizes the session immediately with whatever evidence was recorded before the restart.

### §23.4 Session configuration parameters

`[FROZEN]` — All timing is institution-configurable. Nothing is hardcoded.

| Parameter | Description |
|---|---|
| `period_start_time` | From timetable |
| `period_end_time` | From timetable |
| `attendance_window_total_minutes` | **10 minutes** — total attendance window (§18) |
| `attendance_window_start_offset_minutes` | Minutes before period start to activate session |
| `intensive_observation_minutes` | **2 minutes** — duration of intensive evidence-collection phase (§18) |
| `evidence_window_end_offset` | Minutes after period start when evidence window closes |
| `finalization_buffer_minutes` | Grace period before session is locked |
| `sampling_interval_seconds` | How often to sample per track |
| `confirmed_track_resample_interval_seconds` | How often to spot-check CONFIRMED tracks |
| `min_confirmed_observations` | Minimum observations for CONFIRMED status |
| `high_confidence_threshold` | Score threshold for CONFIRMED |
| `low_confidence_threshold` | Score threshold for CANDIDATE |
| `contradiction_threshold` | Maximum candidate flips before PV |
| `liveness_failure_threshold` | Consecutive liveness failures before PV |
| `grid_rows` / `grid_cols` | Classroom-specific grid dimensions (default 3×3, configurable 5×5+, §22.1) |
| `grid_context_weight_enabled` | Whether γ is active for this classroom/section (data-sufficiency gate, §22.5) |

## §24. TIMETABLE

### §24.1 Timetable as the attendance scheduler's input

The `Timetable` table defines recurring scheduled classes: section + subject + faculty + classroom + day-of-week + period + time. The scheduler reads this table to determine what sessions to create and resolves the Camera → Room → Timetable context chain (§10.2). The Timetable is modified only by HOD/Principal through the timetable management interface, never by the attendance engine or scheduler.

### §24.2 Multiple simultaneous sessions

Multiple classrooms may have active sessions at the same time. The CCTV attendance engine runs as independent pipeline instances per classroom — each an independent classroom pipeline with no cross-camera or cross-classroom fusion, sharing only the PostgreSQL database, not inference state. Each instance writes to its own `Attendance_Session` record and its own set of `Attendance_Record` rows. Example: at 10:00, both Room 101 and Room 205 have active periods — the scheduler activates both sessions and starts both pipelines independently.

### §24.3 Timetable change handling

`[FROZEN]` — When a timetable entry changes (HOD updates it): future sessions are created from the updated entry; historical sessions retain their original timetable context (the FK to `Timetable` preserves the original faculty/subject/classroom assignment at the time of the session); there is no retroactive change to past attendance. Changing today's timetable must never silently rewrite yesterday's attendance.

## §25. CLASS SWAP / TEMPORARY SUBSTITUTION

`[FROZEN]` — A temporary substitution does NOT modify the master `Timetable`. It creates a `class_swap` record that overrides which faculty runs a specific slot on a specific date.

### §25.1 Workflow

1. Faculty A requests a swap: "I cannot teach Section 1A's Math class on 2026-08-07. Please substitute with Faculty B."
2. HOD reviews and approves (or rejects) the request.
3. On `swap_date`, the scheduler checks `class_swap` before creating the `Attendance_Session`. If an approved swap exists for `(timetable_id, swap_date)`, the session is created with `substitute_faculty_id = Faculty B's ID`.
4. Faculty B sees this session in their dashboard for that day.
5. The session's `faculty_id` retains the original assignment; `substitute_faculty_id` records who actually ran the class.
6. After the session, `class_swap.status → 'completed'`.
7. The master `Timetable` row is unchanged for all other dates.

### §25.2 CCTV attendance with substitution

The CCTV pipeline runs as normal. The substitute faculty handles Pending Verification review and can enter manual attendance. The class teacher and original faculty's HOD retain audit access.

## §26. MANUAL ATTENDANCE FALLBACK

`[FROZEN]` — When CCTV-based attendance is unavailable (camera offline, inference node failure, stream error, total network failure), faculty must be able to enter attendance manually within the same `Attendance_Session`.

### §26.1 Activation

- **Automatically:** when `camera_health.status = 'offline'` during an active session; system notifies faculty and presents the manual entry interface.
- **Manually:** faculty can switch to manual mode at any time during an active session.

### §26.2 Manual entry behavior

Faculty marks each student Present or Absent using the section roster. Each manual entry: creates or updates an `Attendance_Record` with `is_manual_override = TRUE`; creates an `attendance_corrections` record; is attributed to the faculty member's authenticated session; is logged to `audit_log`. Manual entries can coexist with CCTV-generated records in the same session — if CCTV already marked some students CONFIRMED before the camera failed, those records are preserved; faculty manually enters the remaining students.

`[FROZEN]` — Camera failure must NEVER automatically mark every student absent (§42, §46).

### §26.3 Audit

`[FROZEN]` — All manual entries and corrections are auditable. `attendance_corrections` is an append-only record of every change: who changed what, from what status, to what status, with a required reason, and at what time. Original AI decisions are preserved and never overwritten.

---

# PART V — DATABASE ARCHITECTURE

## §27. DATABASE DESIGN PRINCIPLES

`[FROZEN]`

1. PostgreSQL is the single source of truth for all structured data. No CSV, no secondary databases, no separate vector store.
2. Derived values are never stored statically. CGPA, `attendance_rate`, assignments-submitted count, and past-failures are computed at query time from source records.
3. Historical records are preserved. Soft-deletion for students/faculty. Append-only corrections for attendance. Old embeddings deactivated (not deleted) on re-enrollment. Section/faculty/timetable/camera changes never overwrite historical context.
4. Session state machine is enforced at the database level via `UNIQUE(timetable_id, date)`, not only in application code.
5. Every biometric operation is logged to `audit_log`. Read access is logged, not only writes.
6. One attendance table architecture: `Attendance_Session` and `Attendance_Record` are the only attendance tables; relationships determine scope. No per-section, per-classroom, per-date, or per-semester attendance tables.
7. No table exists without a clear responsibility. Tables are added only when they solve a specific problem that cannot be cleanly solved by another table — existing entities are extended in preference to creating duplicates (e.g., the seat-grid feature extends the existing recognition/tracking schema via one new table, §28, rather than a parallel attendance subsystem).

## §28. COMPLETE TABLE DEFINITIONS

*(All tables below are unchanged from the frozen baseline unless explicitly marked "NEW" or "EXTENDED — v5.0.")*

### TABLE: `users`

Purpose: Single authentication surface for all user types.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `email` | VARCHAR(255) | UNIQUE NOT NULL | Login identifier |
| `password_hash` | VARCHAR(255) | NOT NULL | bcrypt or argon2id; never plaintext |
| `role` | ENUM | NOT NULL | `'student'`, `'faculty'`, `'hod'`, `'principal'` |
| `is_active` | BOOLEAN | DEFAULT TRUE | Soft-delete; inactive users cannot log in |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |
| `last_login_at` | TIMESTAMPTZ | nullable | |

Indexes: `(email)`, `(role)`. Cardinality: one row per user account.

### TABLE: `Master_Student`

Purpose: Student academic identity and profile. Links to `users` for authentication. Contains only static/slowly-changing identity data.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `usn` | VARCHAR(20) | PK | Institution-assigned identifier |
| `user_id` | INTEGER | FK → users.id, UNIQUE NOT NULL | |
| `name` | VARCHAR(255) | NOT NULL | |
| `gender` | VARCHAR(20) | | |
| `department` | VARCHAR(100) | NOT NULL | |
| `date_of_birth` | DATE | | Compute age from this; do not store age |
| `phone` | VARCHAR(20) | | |
| `guardian_contact` | VARCHAR(20) | | |
| `profile_image_path` | TEXT | | Display photo only; not biometric |
| `enrollment_status` | ENUM | NOT NULL | `'pending_biometric'`, `'enrolled'`, `'inactive'`, `'graduated'` |
| `consent_given_at` | TIMESTAMPTZ | nullable | NULL until biometric consent explicitly accepted |
| `consent_version` | VARCHAR(20) | nullable | Version of consent text accepted |
| `partial_face_covering_policy_flag` | BOOLEAN | DEFAULT FALSE | *(EXTENDED — v5.0)* Institution-documented identification policy flag for students with partial face coverings (§9.4); surfaces a PV note only, never auto-identifies |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |
| `updated_at` | TIMESTAMPTZ | | |

NOT stored here (computed at query time): attendance_rate, CGPA, assignments_submitted, past_failures, age.
Indexes: `(user_id)`, `(department)`, `(enrollment_status)`. Cardinality: one row per student.

### TABLE: `Master_Faculty`

Purpose: Faculty identity and role. HOD and Principal are role values in `users.role`.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `faculty_id` | SERIAL | PK | |
| `user_id` | INTEGER | FK → users.id, UNIQUE NOT NULL | |
| `name` | VARCHAR(255) | NOT NULL | |
| `department` | VARCHAR(100) | NOT NULL | |
| `designation` | VARCHAR(100) | | e.g., "Assistant Professor" |
| `phone` | VARCHAR(20) | | |
| `is_class_teacher` | BOOLEAN | DEFAULT FALSE | Indicates class-teacher role for a section |
| `is_active` | BOOLEAN | DEFAULT TRUE | |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |

Indexes: `(user_id)`, `(department)`. Cardinality: one row per faculty member.

### TABLE: `academic_years`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `label` | VARCHAR(20) | NOT NULL | e.g., "2025-26" |
| `start_date` | DATE | NOT NULL | |
| `end_date` | DATE | NOT NULL | |
| `is_current` | BOOLEAN | DEFAULT FALSE | |

Constraint: at most one row with `is_current = TRUE` (partial unique index).

### TABLE: `semesters`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `academic_year_id` | INTEGER | FK → academic_years.id NOT NULL | |
| `label` | VARCHAR(20) | NOT NULL | e.g., "Odd 2025", "Sem 3" |
| `start_date` | DATE | NOT NULL | |
| `end_date` | DATE | NOT NULL | |
| `is_current` | BOOLEAN | DEFAULT FALSE | |

Constraint: partial unique index on `is_current = TRUE` per `academic_year_id`.

### TABLE: `departments`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `code` | VARCHAR(10) | UNIQUE NOT NULL | e.g., "CS", "ECE" |
| `name` | VARCHAR(100) | NOT NULL | |
| `hod_faculty_id` | INTEGER | FK → Master_Faculty.faculty_id, nullable | Current HOD |

### TABLE: `subjects`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `code` | VARCHAR(20) | UNIQUE NOT NULL | |
| `name` | VARCHAR(255) | NOT NULL | |
| `credits` | SMALLINT | NOT NULL | For SGPA computation |
| `type` | ENUM | NOT NULL | `'theory'`, `'lab'`, `'elective'` |
| `department_id` | INTEGER | FK → departments.id | |

### TABLE: `classrooms`

Purpose: Physical classroom with CCTV camera configuration. `[EXTENDED — v5.0]` — added grid-configuration and camera-management fields to fully support §10.2 and §22.1 without hard-coding.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `name` | VARCHAR(50) | NOT NULL | e.g., "Room 101" |
| `building` | VARCHAR(100) | | |
| `floor` | SMALLINT | | |
| `capacity` | SMALLINT | | |
| `camera_name` | VARCHAR(100) | | *(NEW)* Human-readable Camera Name/ID shown in HOD camera-management UI (§40) |
| `cctv_rtsp_url` | TEXT | | Encrypted; nullable if no CCTV |
| `cctv_resolution` | VARCHAR(20) | | e.g., "1080p" |
| `camera_status` | ENUM | DEFAULT `'inactive'` | *(NEW)* `'active'`, `'inactive'`, `'testing'` — administrative enable/disable state, distinct from live `camera_health.status` |
| `grid_rows` | SMALLINT | DEFAULT 3 | *(NEW)* Configurable seat-grid rows for this classroom's camera view (§22.1) |
| `grid_cols` | SMALLINT | DEFAULT 3 | *(NEW)* Configurable seat-grid columns |
| `is_active` | BOOLEAN | DEFAULT TRUE | |

`[FROZEN]` — Room information is entirely database-driven; room numbers and camera stream URLs are never hard-coded in the attendance engine (§10.2, NG13).

### TABLE: `Class_Section`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `semester_id` | INTEGER | FK → semesters.id NOT NULL | |
| `department_id` | INTEGER | FK → departments.id NOT NULL | |
| `year_of_study` | SMALLINT | NOT NULL | 1–4 |
| `section_label` | VARCHAR(10) | NOT NULL | e.g., "A", "B" |
| `class_teacher_id` | INTEGER | FK → Master_Faculty.faculty_id, nullable | |
| `classroom_id` | INTEGER | FK → classrooms.id, nullable | *(NEW — v5.0)* Current classroom allocation for this section (§29, §30); historical allocations tracked via Timetable, not overwritten here retroactively |
| `expected_strength` | SMALLINT | | Updated when students are assigned |

Constraint: `UNIQUE(semester_id, department_id, year_of_study, section_label)`. Indexes: `(semester_id, department_id)`.

### TABLE: `section_enrollments`

Purpose: Time-scoped many-to-many between students and sections; preserves historical section context on transfer.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `section_id` | INTEGER | FK → Class_Section.id NOT NULL | |
| `valid_from` | DATE | NOT NULL | |
| `valid_to` | DATE | nullable | NULL = currently enrolled |

Constraint: partial unique index on `(usn) WHERE valid_to IS NULL`. Indexes: `(usn)`, `(section_id)`.

`[FROZEN]` — Whenever a student changes section: effective date recorded, historical membership remains available, historical attendance retains the original section context, historical academic records are never corrupted or overwritten.

### TABLE: `faculty_subject_assignments`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `faculty_id` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | |
| `subject_id` | INTEGER | FK → subjects.id NOT NULL | |
| `section_id` | INTEGER | FK → Class_Section.id NOT NULL | |
| `semester_id` | INTEGER | FK → semesters.id NOT NULL | |

Constraint: `UNIQUE(faculty_id, subject_id, section_id, semester_id)`.

`[FROZEN]` — Faculty identity remains attached to historical attendance sessions, marks, assignments, and academic records even if faculty later becomes inactive.

### TABLE: `Timetable`

Purpose: Schedule definition; the source the attendance scheduler and camera→room resolution chain (§10.2, §24) read from.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `semester_id` | INTEGER | FK → semesters.id NOT NULL | |
| `section_id` | INTEGER | FK → Class_Section.id NOT NULL | |
| `subject_id` | INTEGER | FK → subjects.id NOT NULL | |
| `faculty_id` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | |
| `classroom_id` | INTEGER | FK → classrooms.id NOT NULL | |
| `day_of_week` | SMALLINT | NOT NULL | 0=Monday…4=Friday (per institution) |
| `period_number` | SMALLINT | NOT NULL | 1–N per institution |
| `start_time` | TIME | NOT NULL | |
| `end_time` | TIME | NOT NULL | |
| `is_active` | BOOLEAN | DEFAULT TRUE | |

Constraint: `UNIQUE(semester_id, section_id, day_of_week, period_number)`. Indexes: `(semester_id, day_of_week, start_time)`, `(classroom_id, day_of_week)`.

### TABLE: `class_swap`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `timetable_id` | INTEGER | FK → Timetable.id NOT NULL | |
| `swap_date` | DATE | NOT NULL | |
| `original_faculty_id` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | |
| `substitute_faculty_id` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | |
| `requested_by` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | |
| `approved_by` | INTEGER | FK → Master_Faculty.faculty_id, nullable | |
| `status` | ENUM | NOT NULL | `'requested'`, `'approved'`, `'rejected'`, `'completed'` |
| `requested_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |
| `approved_at` | TIMESTAMPTZ | nullable | |
| `reason` | TEXT | | |

Constraint: `UNIQUE(timetable_id, swap_date)`.

### TABLE: `holidays`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `date` | DATE | UNIQUE NOT NULL | |
| `label` | VARCHAR(100) | | |
| `academic_year_id` | INTEGER | FK → academic_years.id | |
| `affects_attendance` | BOOLEAN | DEFAULT TRUE | Some holidays may not cancel classes |

### TABLE: `model_versions`

Purpose: Tracks face recognition model versions. Mandatory before any embedding is stored.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `name` | VARCHAR(100) | NOT NULL | e.g., "adaface-ir50-webface12m-v1" |
| `framework` | VARCHAR(50) | | e.g., "onnxruntime", "pytorch" |
| `embedding_dimensions` | SMALLINT | NOT NULL | e.g., 512 |
| `geometry_dimensions` | SMALLINT | | Landmark geometry vector size |
| `model_file_hash` | VARCHAR(64) | | SHA-256 of model weights file |
| `released_at` | TIMESTAMPTZ | | |
| `deprecated_at` | TIMESTAMPTZ | nullable | |
| `notes` | TEXT | | Includes representative-embedding generation method, α/β/γ calibration notes |

`[FROZEN]` — Must be created and populated before any `Students_Encoding` row is inserted.

### TABLE: `enrollment_sessions`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `status` | ENUM | NOT NULL | `'pending'`, `'processing'`, `'completed'`, `'failed'`, `'rejected'` |
| `rejection_reason` | TEXT | nullable | Human-readable; shown to student |
| `frames_extracted` | SMALLINT | nullable | |
| `frames_accepted` | SMALLINT | nullable | After quality filtering |
| `embeddings_generated` | SMALLINT | nullable | |
| `model_version_id` | INTEGER | FK → model_versions.id | |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |
| `completed_at` | TIMESTAMPTZ | nullable | |

Indexes: `(usn, status)`. Cardinality: multiple rows per student (initial + re-enrollments).

### TABLE: `Students_Encoding`

Purpose: Face embedding gallery and facial geometry features for each enrolled student — the biometric template store used by CCTV recognition.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `enrollment_session_id` | INTEGER | FK → enrollment_sessions.id NOT NULL | |
| `model_version_id` | INTEGER | FK → model_versions.id NOT NULL | |
| `embedding` | vector(512) | NOT NULL | Primary biometric signal; pgvector type |
| `geometry_features` | vector(N) | nullable | Normalized landmark geometry; N from model_versions.geometry_dimensions |
| `pose_label` | ENUM | NOT NULL | `'front'`, `'left'`, `'right'`, `'up'`, `'down'`, `'other'`, `'representative'` |
| `is_representative` | BOOLEAN | DEFAULT FALSE | TRUE for the 16th aggregate representation |
| `quality_score` | FLOAT | NOT NULL | 0.0–1.0 |
| `source_frame_ref` | TEXT | nullable | Encrypted path to retained crop (if retention policy allows) |
| `is_active` | BOOLEAN | DEFAULT TRUE | FALSE for superseded (re-enrolled) embeddings |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |

Cardinality: ~16 active rows per student per active enrollment. Indexes: `(usn, is_active, model_version_id)` — primary gallery lookup index.

`[FROZEN]` — Old embeddings are set `is_active = FALSE` on re-enrollment, never deleted. This table is never mutated by attendance-observation or Pending-Verification flows (§20.3, §51).

### TABLE: `camera_health`

Purpose: Proactive CCTV failure detection.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `classroom_id` | INTEGER | FK → classrooms.id, UNIQUE NOT NULL | One health record per classroom |
| `last_heartbeat` | TIMESTAMPTZ | | Updated by inference process every N seconds |
| `status` | ENUM | DEFAULT `'online'` | `'online'`, `'offline'`, `'degraded'` |
| `failure_detected_at` | TIMESTAMPTZ | nullable | |
| `notes` | TEXT | nullable | |

Indexes: `(status) WHERE status != 'online'`.

### TABLE: `Attendance_Session`

Purpose: One record per scheduled class occurrence.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `timetable_id` | INTEGER | FK → Timetable.id NOT NULL | |
| `date` | DATE | NOT NULL | |
| `section_id` | INTEGER | FK → Class_Section.id NOT NULL | Denormalized for query efficiency |
| `subject_id` | INTEGER | FK → subjects.id NOT NULL | Denormalized |
| `faculty_id` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | Originally assigned faculty |
| `substitute_faculty_id` | INTEGER | FK → Master_Faculty.faculty_id, nullable | Set if class_swap was applied |
| `classroom_id` | INTEGER | FK → classrooms.id NOT NULL | |
| `period_number` | SMALLINT | NOT NULL | |
| `start_time` | TIMESTAMPTZ | | Actual start (may differ from scheduled) |
| `end_time` | TIMESTAMPTZ | nullable | Set at finalization |
| `attendance_window_total_minutes` | SMALLINT | DEFAULT 10 | *(NEW — v5.0)* Total attendance window for this session (§18); institution-configurable, defaults to 10 |
| `intensive_observation_minutes` | SMALLINT | DEFAULT 2 | *(NEW — v5.0)* Active observation/evidence-collection phase within the window (§18); institution-configurable, defaults to 2 |
| `status` | ENUM | NOT NULL DEFAULT `'scheduled'` | `'scheduled'`, `'active'`, `'finalized'`, `'cancelled'` |
| `cancelled_reason` | TEXT | nullable | |
| `camera_failure_detected` | BOOLEAN | DEFAULT FALSE | |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |

`[FROZEN]` Critical constraint: `UNIQUE(timetable_id, date)` — prevents duplicate sessions on scheduler restart. Indexes: `(date, section_id)`, `(date, classroom_id)`, `(faculty_id, date)`, `(status) WHERE status IN ('scheduled', 'active')`.

### TABLE: `Attendance_Record`

Purpose: One row per student per session. Never overwritten after finalization — corrections go to `attendance_corrections`.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `session_id` | INTEGER | FK → Attendance_Session.id NOT NULL | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `status` | ENUM | NOT NULL DEFAULT `'pending_verification'` | `'present'`, `'absent'`, `'pending_verification'`, `'unresolved'` |
| `confidence_score` | FLOAT | nullable | AI-assigned aggregate confidence |
| `evidence_frame_count` | SMALLINT | nullable | Number of quality observations used |
| `is_manual_override` | BOOLEAN | DEFAULT FALSE | True if faculty manually entered this record |
| `finalized_at` | TIMESTAMPTZ | nullable | Set when session is FINALIZED |

Constraint: `UNIQUE(session_id, usn)`. Indexes: `(usn)`, `(session_id, status)`, `(session_id)`.

`[FROZEN]` — Records are created for all enrolled students when the session becomes ACTIVE (`status = 'pending_verification'` initially). Updated by the AI engine during the session; locked at finalization.

### TABLE: `attendance_corrections`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `record_id` | INTEGER | FK → Attendance_Record.id NOT NULL | |
| `corrected_by` | INTEGER | FK → users.id NOT NULL | |
| `old_status` | ENUM | NOT NULL | Status before correction |
| `new_status` | ENUM | NOT NULL | Status after correction |
| `reason` | TEXT | NOT NULL | Cannot be empty; forces justification |
| `corrected_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |

`[FROZEN]` — The displayed attendance status is the most recent correction's `new_status` if any exist, otherwise `Attendance_Record.status`. Logic lives in a database view or application query layer.

### TABLE: `pending_verification_reviews`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `session_id` | INTEGER | FK → Attendance_Session.id NOT NULL | |
| `track_reference` | VARCHAR(50) | | Internal CV pipeline track ID |
| `face_crops_shown` | TEXT[] | | Array of encrypted paths to crops shown |
| `candidate_scores` | JSONB | | Top candidates + scores at review time |
| `grid_context_shown` | JSONB | nullable | *(NEW — v5.0)* Grid-context contribution shown to faculty, if γ was active for this session (§22.5) |
| `resolved_usn` | VARCHAR(20) | FK → Master_Student.usn, nullable | NULL if unresolvable |
| `resolution_type` | ENUM | NOT NULL | `'identified'`, `'marked_absent'`, `'unresolvable'` |
| `reviewed_by` | INTEGER | FK → users.id NOT NULL | |
| `reviewed_at` | TIMESTAMPTZ | NOT NULL | |

### TABLE: `seat_grid_history` *(NEW — v5.0)*

Purpose: Stores the probabilistic, adaptive grid-position distribution per student per classroom/section context (§22.3, §22.4), learned only from reliably-confirmed identity observations. This is the sole new table required to support historical seat-grid intelligence; it extends the existing recognition schema rather than duplicating it.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `classroom_id` | INTEGER | FK → classrooms.id NOT NULL | Grid geometry is classroom/camera-specific (§22.1) |
| `section_id` | INTEGER | FK → Class_Section.id NOT NULL | |
| `grid_row` | SMALLINT | NOT NULL | |
| `grid_col` | SMALLINT | NOT NULL | |
| `observation_count` | INTEGER | DEFAULT 0 | Count of reliable (CONFIRMED or faculty-confirmed PV) observations at this cell |
| `probability` | FLOAT | | Derived: this cell's share of the student's total reliable observations in this classroom/section (§22.3) |
| `first_observed_at` | TIMESTAMPTZ | | |
| `last_observed_at` | TIMESTAMPTZ | | Used to detect and adapt to seat changes (§22.3) |

Constraint: `UNIQUE(usn, classroom_id, section_id, grid_row, grid_col)`. Indexes: `(usn, classroom_id, section_id)` — primary lookup for γ computation in §17.2.

`[FROZEN]` — Rows in this table are written to only from `CONFIRMED` track finalization and from faculty-confirmed `pending_verification_reviews` (`resolution_type = 'identified'`); never from `CANDIDATE` or `UNRESOLVED` tracks. This table is read-only contextual input to §17.2 Step 2's `grid_context_score`; it is never queried to produce a candidate identity on its own (§22.2).

### TABLE: `student_profile_survey`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn, UNIQUE NOT NULL | |
| `family_income_bracket` | VARCHAR(50) | | Bracket (not exact; reduces sensitivity) |
| `parental_education_level` | VARCHAR(50) | | |
| `scholarship_status` | BOOLEAN | | |
| `extra_curricular_participation` | VARCHAR(100) | | |
| `sports_participation` | BOOLEAN | | |
| `study_hours_per_week_self_reported` | SMALLINT | | Low reliability; self-reported |
| `captured_at` | TIMESTAMPTZ | NOT NULL | |
| `updated_at` | TIMESTAMPTZ | | |

Access: HOD and Principal API endpoints only.

### TABLE: `assignments`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `faculty_id` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | |
| `subject_id` | INTEGER | FK → subjects.id NOT NULL | |
| `section_id` | INTEGER | FK → Class_Section.id NOT NULL | |
| `title` | VARCHAR(255) | NOT NULL | |
| `description` | TEXT | | |
| `release_date` | DATE | NOT NULL | Visible to students from this date |
| `deadline` | TIMESTAMPTZ | NOT NULL | |
| `max_marks` | SMALLINT | | |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |

### TABLE: `assignment_submissions`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `assignment_id` | INTEGER | FK → assignments.id NOT NULL | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `submitted_at` | TIMESTAMPTZ | nullable | |
| `file_ref` | TEXT | nullable | Storage reference |
| `status` | ENUM | DEFAULT `'not_submitted'` | `'not_submitted'`, `'submitted'`, `'late_submitted'` |
| `marks_awarded` | SMALLINT | nullable | Set by faculty after review |

Constraint: `UNIQUE(assignment_id, usn)`.

### TABLE: `examinations`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `semester_id` | INTEGER | FK → semesters.id NOT NULL | |
| `subject_id` | INTEGER | FK → subjects.id NOT NULL | |
| `section_id` | INTEGER | FK → Class_Section.id NOT NULL | |
| `title` | VARCHAR(255) | NOT NULL | e.g., "Internal Assessment 1" |
| `exam_date` | DATE | | |
| `max_marks` | SMALLINT | NOT NULL | |
| `pass_threshold` | SMALLINT | | Marks below this generate a warning |
| `scheduled_by` | INTEGER | FK → Master_Faculty.faculty_id | |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |

### TABLE: `marks`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `examination_id` | INTEGER | FK → examinations.id NOT NULL | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `marks_obtained` | SMALLINT | nullable until entered | |
| `entered_by` | INTEGER | FK → Master_Faculty.faculty_id | |
| `entered_at` | TIMESTAMPTZ | | |
| `is_published` | BOOLEAN | DEFAULT FALSE | Visible to students only when TRUE |

Constraint: `UNIQUE(examination_id, usn)`.

### TABLE: `leave_requests`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `faculty_id` | INTEGER | FK → Master_Faculty.faculty_id NOT NULL | |
| `leave_date` | DATE | NOT NULL | |
| `reason` | TEXT | | |
| `status` | ENUM | DEFAULT `'pending'` | `'pending'`, `'approved'`, `'rejected'` |
| `approved_by` | INTEGER | FK → Master_Faculty.faculty_id, nullable | |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |

### TABLE: `warnings`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `user_id` | INTEGER | FK → users.id NOT NULL | The user who should see this warning |
| `type` | VARCHAR(50) | NOT NULL | e.g., `'low_attendance'`, `'camera_failure'` |
| `severity` | ENUM | NOT NULL | `'info'`, `'warning'`, `'critical'` |
| `subject_id` | INTEGER | FK → subjects.id, nullable | |
| `session_id` | INTEGER | FK → Attendance_Session.id, nullable | |
| `message` | TEXT | NOT NULL | Human-readable warning text |
| `is_active` | BOOLEAN | DEFAULT TRUE | |
| `generated_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |
| `acknowledged_at` | TIMESTAMPTZ | nullable | |
| `resolved_at` | TIMESTAMPTZ | nullable | |

Indexes: `(user_id, is_active)`.

### TABLE: `audit_log`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | BIGSERIAL | PK | High write volume; BIGSERIAL |
| `user_id` | INTEGER | FK → users.id, nullable | NULL for system-initiated operations |
| `action` | VARCHAR(100) | NOT NULL | e.g., `'read_embedding'`, `'correct_attendance'`, `'camera_add'`, `'camera_deactivate'` |
| `entity_type` | VARCHAR(50) | NOT NULL | e.g., `'Students_Encoding'`, `'Attendance_Record'`, `'classrooms'` |
| `entity_id` | TEXT | NOT NULL | PK of the affected entity (as text) |
| `ip_address` | INET | | |
| `user_agent` | TEXT | | |
| `timestamp` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |
| `metadata` | JSONB | nullable | Additional context |

Indexes: `(user_id, timestamp)`, `(entity_type, entity_id)`, `(timestamp)` — consider monthly partitioning for high volume.

### TABLE: `chatbot_conversations`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `user_id` | INTEGER | FK → users.id NOT NULL | |
| `messages` | JSONB | NOT NULL | Array of `{role, content, timestamp}` |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | |
| `last_active` | TIMESTAMPTZ | | |
| `is_active` | BOOLEAN | DEFAULT TRUE | |

### TABLE: `projects`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | SERIAL | PK | |
| `usn` | VARCHAR(20) | FK → Master_Student.usn NOT NULL | |
| `semester_id` | INTEGER | FK → semesters.id NOT NULL | |
| `title` | VARCHAR(255) | NOT NULL | |
| `description` | TEXT | | |
| `status` | ENUM | DEFAULT `'in_progress'` | `'in_progress'`, `'submitted'`, `'completed'` |
| `submitted_at` | TIMESTAMPTZ | nullable | |

### Tables explicitly NOT created

| Would-be table | Why it does not exist |
|---|---|
| `dropout_predictions` as a store | Predictions computed on demand from live data; storing creates stale values. Use a scheduled materialized view if query caching is needed. |
| `attendance_by_month` | This is a query, not a table. |
| `student_attendance_summary` | Computed from Attendance_Record at query time. Materialized view if performance requires. |
| `daily_attendance` | Replaced entirely by Attendance_Session + Attendance_Record. |
| `attendance_1A`, `attendance_1B`, etc. | Explicitly prohibited; see §27 principle 6. |
| `student_seat_assignments` (permanent seat lock) | Explicitly prohibited; see §22.3 — seat history must remain probabilistic and adaptive, never a permanent mapping. |

## §29. ENTITY RELATIONSHIPS (ASCII DIAGRAM)

```
users
├──[1:1]── Master_Student (user_id FK) ──[1:N]── section_enrollments ──[N:1]── Class_Section
│                │                                                              │
│                │                                                              ├── semester_id → semesters → academic_years
│                │                                                              ├── class_teacher_id → Master_Faculty
│                │                                                              └── classroom_id → classrooms
│                │
│                ├──[1:N]── Students_Encoding ──── model_version_id → model_versions
│                │            └── enrollment_session_id → enrollment_sessions
│                │
│                ├──[1:N]── seat_grid_history ──── classroom_id → classrooms
│                │                                 section_id → Class_Section
│                │
│                ├──[1:1]── student_profile_survey
│                │
│                ├──[1:N]── Attendance_Record ──[N:1]── Attendance_Session
│                │            └──[1:N]── attendance_corrections
│                │
│                ├──[1:N]── assignment_submissions ──[N:1]── assignments
│                ├──[1:N]── marks ──[N:1]── examinations
│                └──[1:N]── projects
│
├──[1:1]── Master_Faculty (user_id FK)
│           ├──[1:N]── faculty_subject_assignments ──── subject_id → subjects
│           │                                           section_id → Class_Section
│           └──[1:N]── class_swap
│
├──[1:N]── chatbot_conversations
├──[1:N]── audit_log
└──[1:N]── warnings

Timetable
├── section_id → Class_Section
├── subject_id → subjects
├── faculty_id → Master_Faculty
├── classroom_id → classrooms ──[1:1]── camera_health
└──[1:N]── Attendance_Session (timetable_id FK)
             ├──[1:N]── Attendance_Record
             │            └──[1:N]── attendance_corrections
             └──[1:N]── pending_verification_reviews

academic_years ──[1:N]── semesters ──[1:N]── Class_Section ──[1:N]── Timetable
academic_years ──[1:N]── holidays
departments ──[1:N]── subjects
              └──[1:N]── Class_Section
              └──[1:N]── Master_Faculty
```

## §30. INDEXING STRATEGY

**Critical indexes for attendance queries**

```sql
-- Session lookup by date range + section (most common query)
CREATE INDEX idx_att_session_date_section ON Attendance_Session(date, section_id);

-- Session lookup by faculty (for faculty dashboard)
CREATE INDEX idx_att_session_faculty_date ON Attendance_Session(faculty_id, date);

-- Session lookup by classroom (for camera/scheduler)
CREATE INDEX idx_att_session_classroom ON Attendance_Session(classroom_id, date);

-- Active/scheduled sessions (scheduler polling)
CREATE INDEX idx_att_session_status ON Attendance_Session(status)
    WHERE status IN ('scheduled', 'active');

-- Student attendance history (most common student query)
CREATE INDEX idx_att_record_usn ON Attendance_Record(usn);

-- Session roll-up (faculty views all records for a session)
CREATE INDEX idx_att_record_session ON Attendance_Record(session_id, status);

-- Below-threshold attendance report
CREATE INDEX idx_att_record_session_status ON Attendance_Record(session_id, status);

-- Gallery lookup (most performance-critical biometric query)
CREATE INDEX idx_encoding_usn_active ON Students_Encoding(usn, is_active, model_version_id);

-- Seat-grid context lookup (§17.2 Step 2, §22)
CREATE INDEX idx_grid_usn_classroom_section ON seat_grid_history(usn, classroom_id, section_id);

-- Active warnings per user
CREATE INDEX idx_warnings_user_active ON warnings(user_id, is_active);

-- Audit log queries
CREATE INDEX idx_audit_user_time ON audit_log(user_id, timestamp);
CREATE INDEX idx_audit_entity ON audit_log(entity_type, entity_id);
```

**Example attendance queries**

```sql
-- 1. Student's attendance for one subject in a semester
SELECT as_.date, as_.period_number, ar.status, ar.confidence_score,
       COALESCE(ac.new_status, ar.status) AS effective_status
FROM Attendance_Record ar
JOIN Attendance_Session as_ ON ar.session_id = as_.id
LEFT JOIN LATERAL (
    SELECT new_status FROM attendance_corrections
    WHERE record_id = ar.id ORDER BY corrected_at DESC LIMIT 1
) ac ON TRUE
WHERE ar.usn = :usn
  AND as_.subject_id = :subject_id
  AND as_.date BETWEEN :semester_start AND :semester_end
ORDER BY as_.date, as_.period_number;

-- 2. Student's overall attendance rate for a semester
SELECT
    COUNT(*) FILTER (WHERE COALESCE(ac_latest.new_status, ar.status) = 'present') AS present,
    COUNT(*) FILTER (WHERE as_.status = 'finalized') AS total,
    ROUND(
        COUNT(*) FILTER (WHERE COALESCE(ac_latest.new_status, ar.status) = 'present')::numeric
        / NULLIF(COUNT(*) FILTER (WHERE as_.status = 'finalized'), 0) * 100, 2
    ) AS rate_pct
FROM Attendance_Record ar
JOIN Attendance_Session as_ ON ar.session_id = as_.id
LEFT JOIN LATERAL (
    SELECT new_status FROM attendance_corrections
    WHERE record_id = ar.id ORDER BY corrected_at DESC LIMIT 1
) ac_latest ON TRUE
WHERE ar.usn = :usn
  AND as_.date BETWEEN :semester_start AND :semester_end;

-- 3. Section attendance for a specific day
SELECT ar.usn, ms.name, COALESCE(ac.new_status, ar.status) AS effective_status
FROM Attendance_Record ar
JOIN Attendance_Session as_ ON ar.session_id = as_.id
JOIN Master_Student ms ON ar.usn = ms.usn
LEFT JOIN LATERAL (
    SELECT new_status FROM attendance_corrections
    WHERE record_id = ar.id ORDER BY corrected_at DESC LIMIT 1
) ac ON TRUE
WHERE as_.section_id = :section_id AND as_.date = :date
ORDER BY ms.name;

-- 4. Students below 75% attendance threshold
SELECT ar.usn, ms.name, dept.name AS department,
       COUNT(*) FILTER (WHERE ar.status = 'present') AS present_count,
       COUNT(*) FILTER (WHERE as_.status = 'finalized') AS total_count,
       ROUND(COUNT(*) FILTER (WHERE ar.status = 'present')::numeric
             / NULLIF(COUNT(*) FILTER (WHERE as_.status = 'finalized'), 0) * 100, 2) AS rate_pct
FROM Attendance_Record ar
JOIN Attendance_Session as_ ON ar.session_id = as_.id
JOIN Master_Student ms ON ar.usn = ms.usn
JOIN departments dept ON ms.department_id = dept.id
WHERE as_.date BETWEEN :semester_start AND :semester_end
GROUP BY ar.usn, ms.name, dept.name
HAVING COUNT(*) FILTER (WHERE ar.status = 'present')::numeric
       / NULLIF(COUNT(*) FILTER (WHERE as_.status = 'finalized'), 0) < 0.75;

-- 5. HOD department attendance for a date range
SELECT s.code, s.name, cs.section_label,
       COUNT(*) FILTER (WHERE ar.status = 'present') AS total_present,
       COUNT(*) FILTER (WHERE as_.status = 'finalized') AS total_sessions
FROM Attendance_Record ar
JOIN Attendance_Session as_ ON ar.session_id = as_.id
JOIN subjects s ON as_.subject_id = s.id
JOIN Class_Section cs ON as_.section_id = cs.id
WHERE cs.department_id = :dept_id
  AND as_.date BETWEEN :start AND :end
GROUP BY s.code, s.name, cs.section_label;
```

---

# PART VI — ACADEMIC ERP MODULES

## §31. STUDENT PORTAL

| Feature | Description |
|---|---|
| Dashboard | Today's classes, overall attendance summary, unacknowledged warnings, pending assignments, recent marks |
| Attendance | Subject-wise and overall attendance with graphical trends; pending-verification sessions labeled "Pending faculty review" |
| Warnings | Dedicated tab with active/resolved warnings (§37) |
| Assignments | Pending (with deadline countdown), submitted, late, overdue |
| Timetable | Current semester schedule |
| Exams | Exam schedule; marks after faculty publication |
| Notes | Faculty-uploaded study materials |
| Profile | Personal info; consent status; re-enrollment request |

Students have no live classroom CCTV access (§43.3).

## §32. FACULTY PORTAL

| Feature | Description |
|---|---|
| Dashboard | Today's classes, active session status, pending PV cases count, unresolved warnings |
| CCTV Attendance | Live session monitoring during active periods: confirmed count, unresolved count, camera status |
| Pending Verification | PV review queue: face crops, candidate suggestions, resolution interface |
| Manual Attendance | Fallback entry interface when CCTV fails or manual override is needed |
| Attendance Corrections | View and create corrections for finalized sessions (audit-logged) |
| Students | Section student list; individual attendance summary; academic standing |
| Assignments | Create, set deadlines, view submissions, award marks |
| Marks | Enter and publish marks for assigned examinations |
| Warnings | Students in assigned sections requiring attention |
| Dropout Risk | Risk indicators for assigned students (labeled as indicators, not facts) |
| Live Camera | Assigned-class camera cards; see §39 |
| Leave Requests | Submit leave application (initiates swap workflow) |
| Class Swap | Request temporary substitution approval |

## §33. CLASS TEACHER PORTAL (additional access within Faculty)

| Feature | Description |
|---|---|
| Section Overview | Full section roster, overall attendance, academic standing summary |
| Section Warnings | Aggregated academic risk warnings for the section |
| Student Monitoring | Detailed per-student view: attendance trends, marks, assignment completion |
| Pending Verification (section) | Access to PV cases for the class teacher's section even when not the assigned subject faculty |
| Section Performance | Section-level performance visualization (§33.1) |
| Section Live Camera | Section/classroom camera context where authorized (§43.3) |

### §33.1 Class Teacher Performance Visualization

`[FROZEN]` — Section-level performance is presented as a pie-chart-style (or equivalent) visualization with explicit, institution-configurable categories at minimum: **Good Performance**, **Average Performance**, **Needs Improvement**, **Critical / At Risk**. Thresholds defining each category are institution-configurable, never hardcoded.

## §34. HOD PORTAL

| Feature | Description |
|---|---|
| Department Overview | Faculty, sections, classrooms, academic analytics, camera health summary |
| Faculty Management | Add faculty, manage accounts, view department/role, assign roles/subjects/sections, modify teaching assignments, view schedules, deactivate faculty (§34.1) |
| Section Management | Create/edit sections; assign/transfer/remove students; manage expected strength; assign/change class teacher; view section rosters (§34.2) |
| Classroom Management | Create classroom records; assign room numbers; associate sections; modify allocation; view current section-room relationships (§34.3) |
| CCTV / Camera Management | Full camera CRUD, connectivity testing, health, grid configuration (§40) |
| Live Camera | Department-scoped live camera access (§39, §43.3) |
| Timetable | Upload and manage department timetable; conflict detection (§34.4) |
| Exam Scheduling | Schedule internal assessments and semester examinations |
| Approvals | Review and approve leave requests and class-swap requests |
| Marks Oversight | Read-only department-wide marks view; corrections require audit trail |
| Warnings | Department-wide academic risk view |
| Dropout Risk | Department-level risk indicators with section breakdown |
| Analytics | Attendance trends, marks distribution, subject-wise performance |

### §34.1 Faculty Management detail

HOD/Principal can: view faculty; add faculty; manage accounts; view department; view role; assign roles; assign subjects; assign faculty to sections; modify teaching assignments; view schedules; deactivate faculty. `[FROZEN]` — Faculty identity remains attached to historical attendance sessions, marks, assignments, and academic records even if faculty later becomes inactive.

### §34.2 Section Management detail

HOD/Principal can: create sections; view sections; assign students; remove students; transfer students; view section rosters; assign Class Teacher; change Class Teacher; allocate classroom/room.

```
Section
    ↓
Students
    ↓
Class Teacher
    ↓
Classroom
    ↓
CCTV Camera
```

During registration, a student's section may be `NULL`; HOD/Principal can later assign the section, transfer it, record an effective date, and preserve previous section history via `section_enrollments`. `[FROZEN]` — Historical attendance retains the section applicable at the time attendance was recorded; the system never overwrites historical section context.

### §34.3 Classroom / Room Management detail

HOD/Principal can: create classroom records; assign room numbers; associate sections with classrooms; modify classroom allocation; view current section-room relationships. `[FROZEN]` — Room information is database-driven; room numbers are never hard-coded in the attendance engine.

### §34.4 Faculty Schedule / Timetable detail

Timetable contains at minimum: Day, Period, Start Time, End Time, Subject, Faculty, Section, Classroom, Semester, Academic Year. HOD/Principal can: create, modify, cancel/remove entries; assign faculty/subject/section/classroom; view weekly schedules; detect conflicts. `[FROZEN]` — Historical attendance sessions preserve historical timetable context; changing today's timetable never silently rewrites yesterday's attendance (§24.3).

### §34.5 HOD / Principal Academic Oversight Dashboard

Dashboard information includes at minimum: total students, students by section, faculty, classes, attendance, low attendance, marks, assignment performance, pending assignments, dropout risk, warnings, timetable, CCTV/camera status. Underlying data must exist regardless of the visualization component used to present it.

## §35. PRINCIPAL PORTAL

Institution-wide equivalents of HOD features, plus: cross-department comparative analytics; institution-level attendance and academic health dashboards; final approval authority for policies and escalated decisions; read access to all audit logs; institution-wide live camera access (§43.3).

## §36. NOTES MODULE

Faculty can upload study materials (PDF, document links) associated with a subject and section. Students in that section can view and download notes. Notes are linked to `subject_id` and `section_id` with an optional visibility date.

## §37. WARNINGS SYSTEM

`[FROZEN]` — Warnings are a first-class product feature, generated from real ERP data, not decorative. They appear in a dedicated Warnings tab in every role's portal and as a badge count in the shared navigation.

**Warning types**

| Code | Trigger condition | Recipients |
|---|---|---|
| `LOW_SUBJECT_ATTENDANCE` | Student attendance for a subject < configured threshold (e.g., 75%) | Student, Class Teacher, Faculty |
| `LOW_OVERALL_ATTENDANCE` | Student overall attendance < configured threshold | Student, Class Teacher |
| `LOW_MARKS` | Student marks below threshold in a published examination | Student, Faculty |
| `INTERNAL_FAILURE` | Student marks below pass threshold | Student, Faculty, HOD |
| `ASSIGNMENT_PENDING` | Assignment deadline within N days; not submitted | Student |
| `ASSIGNMENT_OVERDUE` | Assignment deadline passed; not submitted | Student, Faculty |
| `PROJECT_PENDING` | Project submission approaching; not submitted | Student, Faculty |
| `DROPOUT_RISK_ELEVATED` | Dropout risk indicator above configured level | Faculty (own sections), Class Teacher, HOD |
| `CAMERA_FAILURE` | `camera_health.status = 'offline'` during active session | Faculty (affected session), HOD |
| `UNRESOLVED_ATTENDANCE` | Pending Verification cases awaiting faculty review | Faculty (assigned session) |
| `ENROLLMENT_FAILED` | Student's biometric enrollment rejected | Admin |
| `PENDING_VERIFICATION_OVERDUE` | PV case not reviewed within configured SLA | Faculty, HOD |

**Warning lifecycle**

```
Generated (is_active = TRUE, generated_at set)
    ↓
Displayed in warnings tab + badge count
    ↓
User acknowledges (acknowledged_at set; still active)
    ↓
Underlying condition resolves (resolved_at set, is_active = FALSE)
    ↓
Appears in "Resolved" history view; removed from active list
```

`[FROZEN]` — All warning thresholds (attendance percentage, marks threshold, days before deadline) are institution-configurable, not hardcoded.

**Architecture:** the warning system is a reusable backend service generating warnings from ERP data queries, run on a schedule (nightly for marks/assignment warnings; real-time for camera failure and PV-overdue warnings). The `warnings` table stores all generated warnings; the shared base layout's notifications component polls the warnings API for the current user's active count.

## §38. ASSIGNMENTS MODULE

Faculty creates assignments with: title, description, subject, section, release date, deadline, max marks (optional). Students see assignments in their portal from the release date onward, showing title, subject, deadline, submission status. Students submit files or text via the portal; `assignment_submissions` records timestamp and status (`not_submitted`, `submitted`, `late_submitted`). Faculty views per-assignment submission rate, individual student status, and can award marks. Overdue assignments generate `ASSIGNMENT_OVERDUE` warnings for both student and faculty.

## §39. MARKS, EXAMINATIONS, SGPA/CGPA, AND LIVE CAMERA

### §39.1 Examinations

HOD or authorized faculty schedules examinations per subject/section/semester with max marks, pass threshold, scheduled date. Faculty enters marks per student after the exam; marks are not visible to students until `is_published = TRUE`. After publication: student sees own marks; faculty sees class distribution; HOD sees department analytics. Marks below `pass_threshold` generate `LOW_MARKS`/`INTERNAL_FAILURE` warnings.

### §39.2 SGPA / CGPA

`[EXP-REQUIRED for formula]` — The grading formula and grade point scale vary by institution and are not hardcoded. The institution configures grade-letter boundaries, grade point values, and a credit-weighted SGPA formula. SGPA is computed dynamically from marks records; CGPA is the credit-weighted average across completed semesters. `[FROZEN]` — SGPA/CGPA are computed dynamically, never stored as static columns.

### §39.3 Live Camera Portal

`[FROZEN]` — Both Faculty and HOD/Principal have authorized Live Camera access, scoped per §43.3. The current implementation's working Live Camera UI pattern is preserved where practical — no unnecessary redesign of a working UI.

**Camera cards show:** Camera Name/ID, Room Number, Section, Current Status, Online/Offline. Clicking a card opens the live stream.

**Stream view includes:** live video, fullscreen, camera information, room, section, and attendance session status where applicable.

Distinguish clearly between **already-implemented UI** (camera cards, click-to-open stream, fullscreen — preserved as-is) and **backend required** work:

```
Camera registration
    ↓
Database persistence (classrooms table, §28)
    ↓
Room association
    ↓
Camera health (camera_health table, §28, §46)
    ↓
Timetable resolution (§10.2, §24)
    ↓
Attendance session mapping
    ↓
Live stream authorization (§43.3)
```

## §40. CCTV / CAMERA MANAGEMENT

`[FROZEN]` — HOD/Principal must have dedicated camera-management functionality; it is mandatory. Camera configuration cannot be hard-coded and must be persisted in the database (`classrooms` table, §28).

### §40.1 Add Camera

Requires: **Camera Name/ID**, **Camera Stream URL**, **Room Number**, **Status**. On submission, the configuration is validated (connectivity test, §40.2) before activation and persisted to `classrooms`.

### §40.2 Camera management operations

HOD/Principal can: add camera; edit configuration; change stream URL; change room; enable/disable (`classrooms.camera_status`); test connectivity; view status; view last heartbeat (`camera_health.last_heartbeat`); deactivate/remove; view associated section/classroom; configure the grid dimensions for that classroom's view (`classrooms.grid_rows`/`grid_cols`, §22.1).

`[FROZEN]` — Camera configuration must be validated before activation. Every camera add/edit/enable/disable operation is audit-logged (§45).

### §40.3 Multiple camera devices

`[FROZEN]` — Multiple classroom cameras are supported at the system level. Example:

```
Phone IP Camera   → Room 101
Phone IP Camera   → Room 102
Laptop/USB Camera → Room 103
```

Each operates independently. No multi-camera fusion. No cross-camera identity matching. No assumption that multiple cameras observe the same classroom.

### §40.4 Camera failure

`[FROZEN]` — If a camera becomes unavailable: health monitoring detects failure; the affected attendance session is flagged; faculty is notified; manual attendance remains available; the session does not silently disappear; the failure is audit-logged. Camera failure must never automatically mark every student absent (§26.2, §46.2).

## §40a. ROLE-BASED CAMERA ACCESS

| Role | Access scope |
|---|---|
| Faculty | Only relevant assigned classes/sections/sessions |
| Class Teacher | Relevant section/classroom camera context where authorized |
| HOD | Department-level cameras |
| Principal | Institution-wide cameras |
| Student | No unrestricted classroom CCTV access |

## §40b. HISTORICAL SECTION / ACADEMIC DATA INTEGRITY

`[FROZEN]` — Whenever a student changes section: effective date is recorded, historical membership remains available, historical attendance retains original section context, historical academic records are never corrupted. Whenever faculty assignment changes: historical sessions retain original faculty context. Whenever the timetable changes: historical attendance retains the timetable context applicable at the time. The system must be historically auditable end to end.

## §40c. DROPOUT PREDICTION

### §40c.1 Feature sources

| Feature | Source | Static/Dynamic |
|---|---|---|
| gender | Master_Student | Static |
| department | Master_Student (via departments) | Static |
| age | Derived from date_of_birth | Dynamic (computed) |
| scholarship | student_profile_survey | Semi-static |
| parental_education | student_profile_survey | Static self-reported |
| extra_curricular | student_profile_survey | Semi-static |
| family_income | student_profile_survey | Static self-reported |
| sports_participation | student_profile_survey | Semi-static |
| study_hours_per_week | student_profile_survey | Self-reported; low reliability |
| CGPA | Computed from marks at prediction time | Dynamic |
| attendance_rate | Computed from Attendance_Record at prediction time | Dynamic |
| past_failures | Computed from marks records | Dynamic |
| assignments_submitted | Computed from assignment_submissions | Dynamic |
| projects_completed | Computed from projects table | Dynamic |
| total_activities | Computed or self-reported | Dynamic/semi-static |

`[FROZEN]` — Dynamic features are NEVER stored as static columns in `Master_Student`. They are computed fresh at prediction time from source records.

### §40c.2 Prediction execution

Predictions run as a batch job (configurable schedule; e.g., weekly or on demand by HOD). For each student: (1) compute dynamic feature values from live records, (2) retrieve static features from `student_profile_survey`, (3) pass the feature vector to the trained model, (4) receive a risk score. Risk scores are never written to `Master_Student` as a permanent column. `[IMPL-CHOICE]` — Whether to cache the latest prediction in a materialized view depends on performance requirements.

### §40c.3 UI presentation

`[FROZEN]` — Dropout risk is displayed with a mandatory disclaimer:

> "This risk indicator is generated by a predictive model trained on historical educational data. It is intended as a decision-support tool to help identify students who may benefit from early intervention. It is not a definitive prediction of outcomes. Accuracy depends on the similarity between the training population and this institution's students. Faculty and administration should use this indicator alongside direct student engagement, not as a replacement for it."

Risk indicators are shown as Low/Moderate/High (color-coded) with the most influential features listed — never as a probability percentage. Access: Faculty (own sections), Class Teacher (own section), HOD (department), Principal (institution). Not accessible to students.

---

# PART VII — PLATFORM INFRASTRUCTURE

## §41. PERSISTENT CHATBOT AND SHARED LAYOUT

`[FROZEN]`

### §41.1 Shared layout architecture

Every portal page (`student/dashboard.html`, `faculty/attendance.html`, `hod/analytics.html`, etc.) extends `base.html` and provides only the page-specific content block.

```
base.html (application shell — one file)
├── <head>: common CSS, fonts, scripts
├── Navbar (server-side rendered, role-aware links)
├── Sidebar (server-side rendered, role-aware navigation)
├── .page-content (extended by each page template)
├── Global Warnings/Notifications component
│     (polls warnings API; updates badge count without full refresh)
└── Persistent Chatbot component
      (mounted once; not recreated on page navigation)
```

`[FROZEN]` — The navbar, sidebar, chatbot, and notifications component are defined ONCE in `base.html`. They are NEVER duplicated, copied, or independently re-implemented in any page template.

### §41.2 Role-aware navigation

`[FROZEN]` — Navigation links are rendered server-side based on the authenticated user's role, before the HTML is sent to the browser. Client-side JS may hide/show elements for UX, but security enforcement of page accessibility is at the API layer, not the frontend.

### §41.3 Chatbot persistence

Conversation history is stored in `chatbot_conversations` (PostgreSQL) per authenticated user. On page load, the chatbot component receives current conversation state from the backend. Page navigation does not lose the conversation because the chatbot component is never unmounted. `[IMPL-CHOICE]` — logout policy (preserve vs. clear) is institution-configurable; default recommendation is preserve.

## §42. AUTHENTICATION AND RBAC

`[FROZEN]`

### §42.1 Authentication flow

1. User submits email + password.
2. Backend queries `users WHERE email = :email AND is_active = TRUE`.
3. Verify `password_hash` using bcrypt/argon2id.
4. If valid: issue signed JWT (or server session) containing `user_id`, `role`, `issued_at`, `expires_at`.
5. All subsequent API requests include the token in the Authorization header or cookie.

### §42.2 Authorization enforcement

`[FROZEN]` — Every API endpoint extracts and verifies the JWT/session, checks the user's role against the required permission, and checks that the user is operating on data they are authorized for (e.g., faculty can only modify attendance for sessions with `faculty_id = current_user_faculty_id`). These checks live in backend middleware, not solely in frontend routing. Hiding a UI button is NOT sufficient authorization; every backend operation validates the user's permitted scope independently (e.g., Faculty A must not access Faculty B's unrelated attendance sessions merely by modifying a request URL; students must not access classroom CCTV endpoints; HOD/Principal scope is enforced per the institutional hierarchy).

### §42.3 Password policies

`[IMPL-CHOICE]` — Minimum password length/complexity are institution-configurable. First-time logins (migrated users) require a password reset.

### §42.4 Session security

Tokens have configurable expiry; refresh tokens may enable seamless re-authentication. Logout invalidates the server-side session or adds the token to a deny list. Cookies use `Secure` + `HttpOnly`.

## §43. SECURITY

| Control | Implementation |
|---|---|
| Password storage | bcrypt or argon2id; never plaintext |
| Biometric data at rest | Face embeddings and retained crops encrypted at rest; configured before first enrollment |
| API authorization | Backend middleware; role-based; data-scoped |
| Audit logging | All biometric access + all sensitive mutations logged to `audit_log` |
| Enrollment consent gate | `consent_given_at` must be non-null before any biometric capture or storage |
| Sensitive field access | `family_income`, `parental_education`, dropout risk: HOD/Principal API only |
| Attendance correction attribution | Every correction attributed to authenticated user; original AI decision preserved |
| CCTV stream access | RTSP URL access restricted to the inference service account; URL stored encrypted in `classrooms.cctv_rtsp_url` |
| Camera-management access | Add/edit/enable/disable restricted to HOD/Principal; every operation audit-logged (§40) |

### §43.3 Role-based camera access (cross-reference)

See §40a for the consolidated role-based camera access table.

## §44. BIOMETRIC PRIVACY

`[FROZEN]`

### §44.1 Consent

Students (or guardians for minors) must explicitly accept the biometric consent disclosure before any face capture. The disclosure must: identify collected data (face embeddings, facial geometry features, optional face crops); state purpose (automated attendance identification); state retention period and deletion policy; state who has access (AI pipeline, audit-authorized admins only — not faculty or students directly); be versioned (`consent_version`). No biometric data is captured until `Master_Student.consent_given_at` is set.

### §44.2 Data minimization

Enrollment video is discarded after processing. Only derived representations (embeddings, geometry features, optional face crops) are retained. Retention of face crops (for PV and model migration) must be explicitly configured per institution, documented in the consent disclosure, and subject to a defined retention schedule with automatic deletion.

### §44.3 Data subject rights

Students may: view what biometric representations are stored for them; request re-enrollment; request deletion of biometric data (sets all `Students_Encoding.is_active = FALSE` and schedules encrypted crop deletion; historical attendance records referencing the student are preserved since they contain USN references and statuses, not biometric data). `[FROZEN]` — Biometric deletion does not delete attendance history.

### §44.4 Compliance note

Specific legal obligations under India's Digital Personal Data Protection Act (DPDP) 2023 and applicable state regulations must be reviewed with the institution's legal counsel before deployment. This PRD defines architectural controls; it is not legal advice, though designed to be compatible with DPDP requirements.

## §45. AUDITABILITY

Every sensitive operation produces an `audit_log` record:

| Operation | Logged details |
|---|---|
| Read face embedding | user_id, entity_type='Students_Encoding', entity_id, timestamp |
| Create face embedding | user_id (system), entity_type, entity_id, timestamp |
| Deactivate embedding on re-enrollment | user_id, old embedding IDs, new enrollment session ID |
| Correct attendance | via `attendance_corrections` table (separate, richer record) |
| Resolve Pending Verification | via `pending_verification_reviews` table |
| Enter marks | user_id, examination_id, student USN, marks value, timestamp |
| Publish marks | user_id, examination_id, timestamp |
| Role change | user_id of admin, target user_id, old role, new role, timestamp |
| Access student_profile_survey | user_id, target usn, timestamp |
| Section transfer | via `section_enrollments` history + audit_log entry (§40b) |
| Faculty assignment change | via `faculty_subject_assignments` history + audit_log entry |
| Timetable modification | audit_log entry with before/after values |
| Camera add / edit / activate / deactivate | audit_log entry, `entity_type='classrooms'` (§40) |
| Leave / class-swap approval | audit_log entry referencing `leave_requests` / `class_swap` |

`[FROZEN]` — Audit logs are retained for the institution's configured retention period and are read-only to all users except system processes. This satisfies the mandatory requirement that all administrative and attendance operations — section transfers, faculty assignment changes, timetable modifications, camera changes, attendance corrections, Pending Verification resolutions, human-confirmed identity decisions, leave/class-swap approvals — are auditable, and that historical records are never silently altered.

## §46. CAMERA HEALTH

### §46.1 Heartbeat mechanism

The CCTV inference process for each active classroom updates `camera_health.last_heartbeat` every N seconds (configurable; default 30 seconds). A separate health monitor process transitions `status`: `online → offline` when no heartbeat is received for > 2× the expected interval; `offline → online` when heartbeat resumes.

### §46.2 Failure response

When `camera_health.status` transitions to `offline` during an active session: (1) `Attendance_Session.camera_failure_detected = TRUE`; (2) a `CAMERA_FAILURE` warning is generated for the assigned faculty and HOD; (3) the faculty portal displays a prominent notification linking to Manual Attendance; (4) the inference process stops attempting to process the unavailable stream; (5) the session remains ACTIVE (not cancelled) so manual records can still be written to it. When the stream recovers: if still within the observation window, CCTV processing resumes and continues accumulating evidence; if the finalization buffer has passed, the session proceeds to finalization with available (potentially partial) evidence.

## §47. PERFORMANCE ARCHITECTURE

### §47.1 Confirmed-track short-circuiting

`[FROZEN]` — The primary performance optimization. CONFIRMED tracks do not run full gallery search. GPU compute concentrates on the students who actually need identification.

### §47.2 Frame sampling

`[FROZEN]` — The system samples frames at a configurable interval per track, not every frame.

### §47.3 In-memory evidence store

Track evidence state is maintained in RAM by the inference process during the session. Database writes happen at session finalization (all `Attendance_Records` written in a batch transaction) and at configurable checkpoints for crash recovery (e.g., every 5 minutes, a compressed session-state snapshot written to a `session_checkpoints` table).

### §47.4 Database write batching

At finalization, all `Attendance_Record` rows are written in a single transaction. At session start, all `Attendance_Record` rows (one per enrolled student, `status = 'pending_verification'`) are created in a single INSERT.

### §47.5 pgvector gallery search

Section-scoped gallery search with pgvector's `<=>` cosine distance operator. At 60–100 students × 16 embeddings = 960–1,600 vectors per section search, brute-force cosine in PostgreSQL is sub-millisecond; HNSW indexing is not required until measured performance data justifies it.

### §47.6 Concurrent classrooms

Each classroom runs as an independent inference pipeline instance. Instances share only the PostgreSQL database. `Attendance_Session` handles concurrent writes without conflict because each session has its own `session_id` and its own `Attendance_Record` rows keyed by `UNIQUE(session_id, usn)`. `[EXP-REQUIRED]` — Experiment E4 measures actual per-classroom GPU utilization and determines maximum simultaneous classrooms per inference node.

## §48. FAILURE RECOVERY

| Failure scenario | Detection | Recovery |
|---|---|---|
| CCTV stream drops during session | `camera_health` heartbeat timeout | Faculty notified; manual fallback activated; session stays ACTIVE |
| Inference process crashes | Session `status = 'active'` on startup with no recent heartbeat | Scheduler detects on startup; resumes pipeline if window still open; finalizes with available evidence if window closed |
| Server restart between sessions | No active session found | Normal scheduler creates new sessions for the current day |
| Duplicate session creation on restart | `UNIQUE(timetable_id, date)` rejects INSERT | `ON CONFLICT DO NOTHING`; scheduler finds existing session and resumes |
| Database write failure during finalization | Transaction rollback | Evidence state remains in memory; retry finalization after DB recovery |
| Faculty PV review system unavailable | Session finalized with PV cases in queue | PV cases remain `pending_verification` in Attendance_Record; reviewed when system recovers |
| Timetable not configured for current semester | Scheduler finds no active timetable entries | Alert to HOD; no sessions created; no silent failures |

## §49. CONCURRENCY

| Concurrent scenario | Handling |
|---|---|
| Two classrooms active simultaneously | Independent pipeline instances; independent session/record sets; no conflict |
| Faculty corrects attendance while session is active | `attendance_corrections` write does not conflict with AI pipeline's evidence accumulation; pipeline writes to `Attendance_Record`, corrections appended separately |
| Two faculty resolve the same PV case simultaneously | Row-level locking on `Attendance_Record`; first write succeeds; second receives conflict notification |
| HOD changes timetable during active session | Active session unaffected (created before the change); future sessions use updated timetable |
| Student re-enrolls while session is active | Old embeddings set `is_active = FALSE`; new embeddings written; gallery search query filters on `is_active = TRUE`, so the switch is atomic from the recognition perspective |

## §50. MIGRATION FROM LEGACY CSV / ERP DATA

`[FROZEN]`

### §50.1 Student data migration

From `master.csv` to `Master_Student` + `users`: map CSV columns to database columns; generate `users` rows with temporary passwords (force reset on first login); set `enrollment_status = 'pending_biometric'` for all migrated students.

### §50.2 Face encoding migration

If the legacy system has a single face encoding per student: create a `Students_Encoding` row with `pose_label = 'legacy'`, `quality_score = NULL`, and the legacy encoding as the embedding vector; mark it legacy in `model_versions.notes` if generated by a different model. Students with only legacy single encodings will have low CCTV recognition accuracy and will consistently reach Pending Verification until 15-second video re-enrollment is completed. Re-enrollment is communicated at first login.

### §50.3 Historical attendance migration

From daily attendance CSVs: create `academic_years`/`semesters` for historical periods; create `Attendance_Session` rows (one per class day, flagged as predating the AI system); create `Attendance_Record` rows from present/absent CSV data with `is_manual_override = TRUE`. This preserves historical attendance rates for dropout-prediction feature computation.

### §50.4 Initial attendance-count values

Legacy attendance counts imported as historical records are the baseline; after migration the attendance system is responsible for all new records. Attendance rates are computed from all records (legacy + new) using the same query.

---

# PART VIII — ROLE-PERMISSION MATRIX & USE-CASE TRACEABILITY

## §51. ROLE-PERMISSION MATRIX

`[FROZEN]` — Consolidated permission matrix. Where a more precise permission exists elsewhere in this document (e.g., §5's authorization rules, §16.1's section-scoping), that more precise rule governs; this matrix is the at-a-glance summary and does not narrow any precise rule stated elsewhere.

| Capability | Student | Faculty | Class Teacher | HOD | Principal |
|---|---|---|---|---|---|
| View own profile | Yes | Yes | Yes | Yes | Yes |
| View own attendance | Yes | Yes | Yes | Yes | Yes |
| View assigned student attendance | No | Yes (assigned) | Yes (section) | Yes (department) | Yes (institution) |
| View marks | Own | Assigned | Section | Department | Institution |
| Manage marks | No | Assigned | As authorized | Override/approval | Override/approval |
| Manage assignments | No | Assigned | Section oversight | Department oversight | Institution oversight |
| Manage sections | No | No | No | Yes | Yes |
| Assign Class Teacher | No | No | No | Yes | Yes |
| Allocate classroom | No | No | No | Yes | Yes |
| Manage timetable | No | No | No | Yes | Yes |
| View live cameras | No | Assigned scope | Section scope | Department | Institution |
| Add/edit cameras | No | No | No | Yes | Yes |
| View camera health | No | Assigned scope | Section scope | Department | Institution |
| Approve faculty leave | No | No | No | Yes | Yes |
| Request faculty leave | No | Yes | Yes | Yes* | Yes* |
| Request class swap | No | Yes | Yes | Yes* | Yes* |
| Approve class swap | No | No | No | Yes | Yes |
| Manage faculty | No | No | No | Yes | Yes |
| View dropout indicators | No | Assigned scope | Section | Department | Institution |
| Resolve Pending Verification | No | Assigned sessions | Section scope | Department | Institution |
| View biometric embeddings (raw) | No | No | No | Audit-authorized only | Audit-authorized only |
| Modify biometric gallery | Own (via re-enrollment request) | No | No | No (never silently, §51.1) | No (never silently, §51.1) |
| View audit logs | No | No | No | Yes (read-only) | Yes (read-only) |

*Subject to configured institutional hierarchy.

### §51.1 No unauthorized biometric gallery modification

`[FROZEN]` — Attendance observations, faculty confirmations, and historical seat-grid evidence must NOT silently become permanent enrollment embeddings. The biometric gallery (`Students_Encoding`) is an explicit enrollment/re-enrollment/model-update artifact only (§7.6, §8, §15.3). Faculty confirmations in Pending Verification (§20.3) and grid-history learning (§22.4) may improve future contextual confidence but never mutate `Students_Encoding`. This distinction between **observed attendance evidence** and **enrolled biometric identity data** is structural: the two live in different tables (`seat_grid_history` / `pending_verification_reviews` vs. `Students_Encoding`), written by entirely different code paths, and the latter is writable only by the enrollment pipeline (§7.3) and the re-enrollment flow (§7.6).

## §52. AUTHORIZATION AS A BACKEND REQUIREMENT

`[FROZEN]` — Role-based access control is a backend requirement, not merely a UI restriction (§42.2). Hiding a button is not sufficient authorization; every API/backend operation validates the user's permitted scope. Examples: Faculty A must not access Faculty B's unrelated attendance sessions by modifying a request URL; students must not access classroom CCTV endpoints; HOD/Principal scope is enforced according to the institutional hierarchy at the query level, not only in navigation rendering.

## §53. USE-CASE TRACEABILITY

`[FROZEN]` — For every major functional use case, the system traces: **UI → API/Backend Operation → Database Entity → Authorization → Validation → Resulting State → Audit Requirement.** Below are the required traces for the mandatory use cases; each reuses existing entities defined in §28 rather than introducing duplicates.

| # | Use case | UI | Backend operation | DB entity | Authorization | Validation | Resulting state | Audit |
|---|---|---|---|---|---|---|---|---|
| 1 | Student section transfer | HOD Section Management | `POST /sections/{id}/transfer-student` | `section_enrollments` (new row), `Class_Section.expected_strength` | HOD/Principal only | Target section exists in same/valid semester; effective date ≥ today | Prior `section_enrollments` row gets `valid_to`; new row created with `valid_from` | `audit_log` action=`section_transfer` |
| 2 | Section creation | HOD Section Management | `POST /sections` | `Class_Section` | HOD/Principal only | `UNIQUE(semester_id, department_id, year_of_study, section_label)` | New `Class_Section` row, `expected_strength = 0` | `audit_log` action=`section_create` |
| 3 | Classroom allocation | HOD Classroom Management | `PATCH /sections/{id}/classroom` | `Class_Section.classroom_id` | HOD/Principal only | Classroom exists and `is_active = TRUE` | Section-classroom association updated (current only; historical via Timetable) | `audit_log` action=`classroom_allocate` |
| 4 | Faculty assignment | HOD Faculty Management | `POST /faculty-subject-assignments` | `faculty_subject_assignments` | HOD/Principal only | `UNIQUE(faculty_id, subject_id, section_id, semester_id)` | New assignment row | `audit_log` action=`faculty_assign` |
| 5 | Timetable creation | HOD Timetable | `POST /timetable` | `Timetable` | HOD/Principal only | `UNIQUE(semester_id, section_id, day_of_week, period_number)`; classroom/faculty conflict check | New `Timetable` row, `is_active = TRUE` | `audit_log` action=`timetable_create` |
| 6 | Camera registration | HOD CCTV Management (§40.1) | `POST /classrooms/{id}/camera` | `classrooms` (camera fields) | HOD/Principal only | RTSP URL format valid; room exists | `classrooms.camera_status = 'testing'` pending connectivity check | `audit_log` action=`camera_add` |
| 7 | Camera activation | HOD CCTV Management | `POST /classrooms/{id}/camera/activate` | `classrooms.camera_status`, `camera_health` (new row) | HOD/Principal only | Connectivity test (§40.2) passes | `camera_status = 'active'`; `camera_health.status = 'online'` | `audit_log` action=`camera_activate` |
| 8 | Camera health failure | System (scheduler) | Internal health-monitor process | `camera_health.status`, `Attendance_Session.camera_failure_detected` | System-only write | Heartbeat timeout > 2× interval | `status → offline`; session flagged; `CAMERA_FAILURE` warning generated | `audit_log` action=`camera_failure_detected` (system) |
| 9 | Attendance session creation | System (scheduler) | Internal scheduler process reading §10.2 chain | `Attendance_Session` | System-only write | `UNIQUE(timetable_id, date)` | `status = 'scheduled'` → `'active'` at period start | `audit_log` action=`session_create` (system) |
| 10 | Attendance recognition (per observation) | N/A (background pipeline) | Internal CV pipeline (§17.2) | In-memory `TrackEvidence`; `seat_grid_history` on CONFIRMED | System-only | Quality gate, liveness gate, section-scoped gallery | Track status transitions per §17.6 | `audit_log` on embedding reads (system) |
| 11 | Pending Verification (session end) | Faculty PV Queue (§20.3) | `GET /sessions/{id}/pending-verification` | `Attendance_Record`, `pending_verification_reviews` | Assigned faculty, class teacher, HOD | Session must be in evidence-window-closed state | `Attendance_Record.status = 'pending_verification'` | `pending_verification_reviews` row created on view |
| 12 | Faculty confirmation (PV resolution) | Faculty PV Queue | `POST /pending-verification/{track}/resolve` | `Attendance_Record`, `attendance_corrections`, `pending_verification_reviews`, `seat_grid_history` (on `identified`) | Assigned faculty, class teacher, HOD | `reason` required; `resolution_type` in allowed enum | `Attendance_Record.status` updated; `Students_Encoding` NEVER modified (§51.1) | `pending_verification_reviews` row + `attendance_corrections` row |
| 13 | Attendance correction (post-finalization) | Faculty Attendance Corrections | `POST /attendance-records/{id}/correct` | `attendance_corrections` (append-only) | Assigned faculty, class teacher, HOD | `reason` required, non-empty | Original `Attendance_Record` unchanged; correction appended | `attendance_corrections` row |
| 14 | Leave request | Faculty Personal Operations | `POST /leave-requests` | `leave_requests` | Requesting faculty | `leave_date` valid | `status = 'pending'` | `audit_log` action=`leave_request` |
| 15 | Class swap | Faculty Personal Operations → HOD Approval | `POST /class-swap`, `PATCH /class-swap/{id}/approve` | `class_swap` | Request: faculty; Approve: HOD/Principal | `UNIQUE(timetable_id, swap_date)` | `status: requested → approved → completed` | `audit_log` action=`class_swap_approve` |

---

# PART IX — VALIDATION AND DELIVERY

## §54. EXPERIMENTAL VALIDATION PLAN

`[FROZEN]` — These experiments validate Strategy D's components. They do not select between competing strategies; Strategy D is already chosen. All experiments use the institution's actual classroom, actual 1080p camera at the planned mount position, and students from the actual population. Synthetic, webcam, or lab footage will not predict production performance.

**E1 — Camera and Pixel Feasibility.** Measure actual face pixel heights at all row positions with the 1080p camera at candidate mount positions. Decision: choose the camera position maximizing P10 face height across all rows; establish the minimum usable pixel-height threshold.

**E2 — Recognition Accuracy by Face Pixel Size.** Compare ArcFace vs. AdaFace FPR/accuracy stratified by pixel bucket using enrolled students and row-equivalent test footage. Decision: select the model achieving FPR ≤ 1% at E1's confirmed pixel sizes.

**E3 — Gallery Design.**
- *E3a — Gallery size:* compare accuracy/FPR at gallery sizes 1/5/10/15/20; identify the saturation point (<2% gain).
- *E3b — Representative embedding:* compare naive average, quality-weighted centroid, highest-quality single embedding, K-means prototype. Decision: freeze N; select or drop the representative-embedding method.

**E4 — Temporal Evidence Accumulation Strategy.** Validate quality-weighted top-K aggregation; calibrate `HIGH_THRESHOLD`, `LOW_THRESHOLD`, `MIN_CONFIRMED_OBSERVATIONS`, including outlier-injection resistance tests.

**E5 — Iterative Shrinking Candidate Pool.** Validate that CONFIRMED-track short-circuiting reduces GPU compute without reducing accuracy, on labeled footage run with and without short-circuiting.

**E6 — Face Detector Comparison.** SCRFD vs. RetinaFace vs. a YOLO-face variant on recall by row/pixel size and inference speed.

**E7 — Embedding + Facial Geometry Combined Scoring.** Embedding-only vs. combined (α×embedding + β×geometry) across a range of β. Decision: set β, or β = 0 if geometry adds noise.

**E8 — Liveness / Anti-Spoofing Model.** Printed-photo and phone-screen spoof tests; measure spoof-detection rate and false-rejection rate. Decision: deploy as production gate if false-rejection is low, else relax threshold or defer.

**E9 — Tracker Comparison and YOLO Model Selection.** ByteTrack vs. BoT-SORT track-ID switch rate, occlusion recovery, FPS across crowd density/occlusion scenarios; select tracker and YOLO variant.

**E10 — Full Strategy D End-to-End Validation.** Prerequisite: E1–E9 complete. Full pipeline on a labeled 30–60-student session across normal seating / head turns / back-row heavy / glasses / partial occlusion / late arrivals / seat swaps / absent students (critical: zero false positives) / CCTV interruption / low lighting. **Primary acceptance criterion: zero false positives in the "absent students" scenario.**

**E11 — Historical Seat-Grid Data-Sufficiency Threshold** *(NEW — v5.0)*. Goal: determine the minimum number of reliably-confirmed sessions per classroom/section before γ (grid weight, §17.2, §22.5) is activated above zero, and validate that activating γ at that threshold measurably reduces PV volume for ambiguous tracks without introducing any false positive that would not otherwise have occurred. Method: replay E10's labeled multi-session data with γ = 0 vs. γ activated at candidate thresholds (e.g., after 5/10/20 reliably-confirmed sessions per classroom); measure PV-rate reduction and confirm zero incremental false positives attributable to grid context, including on the "absent students" and "seat swap" scenarios. Decision: freeze the activation threshold and γ magnitude, or leave γ = 0 in production configuration if E11 cannot demonstrate benefit without added risk — the grid feature remains built and available regardless of this decision.

## §55. IMPLEMENTATION PHASES

`[FROZEN]` — Phases are dependency-ordered.

| Phase | Deliverable | Dependencies |
|---|---|---|
| Phase 0 | Architecture review + PRD freeze (this document) | — |
| Phase 0.5 | Experiments E1, E2, E6, E9 on real classroom footage | Phase 0 |
| Phase 1 | PostgreSQL schema (§28), unified `users` table, auth refactor, CSV data migration | Phase 0 |
| Phase 2a | Student enrollment pipeline: video capture → quality → pose detection → embedding + geometry → `Students_Encoding` | Phase 1 |
| Phase 2b | YOLO person detection + ByteTrack tracking (standalone pipeline component) | Phase 1, Phase 0.5 results |
| Phase 3 | Face localization (SCRFD) within person crop + quality gate + preprocessing pipeline | Phase 2b |
| Phase 4 | Embedding generation + geometry extraction + section-scoped gallery search + camera→room→timetable resolution (§10.2) | Phase 2a + Phase 3 |
| Phase 5 | Per-track evidence accumulation + confidence decision + confirmed-track short-circuiting + 10-minute window / 2-minute observation-phase timing (§18) + session finalization | Phase 4 |
| Phase 6 | Pending Verification workflow + faculty review UI + audit trail + `seat_grid_history` write-path (γ = 0 initially, §22.5) | Phase 5 |
| Phase 7 | Timetable scheduler + session state machine + `class_swap` + `camera_health` monitoring + manual fallback + Camera Management UI/backend (§40) | Phase 5 |
| Phase 7.5 | Experiments E3–E5, E7–E8, E10 (requires working pipeline from Phase 5–7) | Phase 5–7 |
| Phase 8 | Student/Faculty/Class Teacher/HOD/Principal dashboards + Role-Permission Matrix enforcement (§51) + shared layout + persistent chatbot + warnings system + Live Camera Portal (§39.3) | Phase 6 + Phase 7 |
| Phase 9 | Assignments + marks + examinations | Phase 8 |
| Phase 9.5 | Experiment E11 (seat-grid data-sufficiency threshold); γ activation if validated | Phase 7.5, sufficient production session history |
| Phase 10 | SGPA/CGPA (after institution confirms grading policy) + dropout prediction | Phase 9 |
| Phase 11 | Leave management + class substitution UI + notes + projects + remaining ERP | Phase 8 |
| Phase 12 | E10 full end-to-end validation; production hardening; threshold finalization | Phase 7.5 |

## §56. ACCEPTANCE CRITERIA

### §56.1 CCTV Attendance Engine

- Enrollment pipeline rejects videos with insufficient lighting, missing poses, insufficient quality frames, or multiple faces — confirmed by `enrollment_session.status = 'rejected'` with reason.
- `consent_given_at` gate: no biometric capture possible until consent is set.
- `Students_Encoding` contains ~15 individual + 1 representative row per student per completed enrollment, with `geometry_features` populated alongside embeddings.
- YOLO detects persons; tracker assigns and maintains Track IDs across frames.
- Face detector runs within the person crop (not full frame).
- Quality gate discards below-threshold face crops before recognition.
- Recognition is section-scoped (not institution-wide).
- Camera → Room → Timetable → Section → Subject → Faculty resolution is fully dynamic; no room number or camera URL is hard-coded anywhere in the attendance engine (verified by grep/static-analysis review of the recognition codebase against `classrooms`/`Timetable` lookups only).
- Confirmed tracks exit expensive recognition; only unresolved/candidate tracks are processed at each interval; confirmed tracks continue to receive lightweight presence/liveness monitoring (§17.5).
- `UNIQUE(timetable_id, date)` prevents duplicate sessions on restart — verified by simulating restart during an active session.
- Session state transitions: scheduled → active → finalized.
- **Given an active class, the attendance session provides a 10-minute attendance window, with a 2-minute active observation period within it** — verified by inspecting `Attendance_Session.attendance_window_total_minutes = 10` and `intensive_observation_minutes = 2` defaults, and by confirming recognition continues (in reduced form) through the full 10 minutes, not stopping at 2.
- `Attendance_Record` created for every enrolled student at session activation.
- `attendance_corrections` are append-only; original records are preserved.
- PV queue surfaces to faculty with face crops, candidate suggestions, and section roster.
- Faculty cannot be forced to select a student; "Unresolvable" is always available.
- Every PV resolution creates a `pending_verification_reviews` record.
- Faculty confirmation in PV never writes to `Students_Encoding` (verified: no code path from `pending_verification_reviews` or `seat_grid_history` writes reaches the gallery table).
- Expected-strength discrepancy is computed and displayed.
- Camera failure triggers faculty notification and manual fallback; never auto-marks all students absent.
- Grid position never independently produces a candidate identity (verified: `seat_grid_history` lookups in §17.2 Step 2 only score candidates already present in the embedding top-K; there is no code path that queries `seat_grid_history` to enumerate candidates).
- Given a student historically appears in grid (2,2), grid history may influence confidence but cannot independently identify the student; given a student changes seats, the system updates positional history (`seat_grid_history.probability`) rather than treating the original seat as permanent identity evidence.
- All five attendance query patterns (§30) execute correctly against real data.
- Zero false positives in the "absent students" scenario of E10, and zero *additional* false positives attributable to grid context in E11.

### §56.2 ERP Modules

- Chatbot history persists across page navigation without state loss.
- Navbar/chatbot defined once in `base.html` — not duplicated in any page template.
- Warning badges update without full page reload; thresholds are configurable and take effect without code deployment.
- Dropout risk predictions display with the mandatory disclaimer text.
- Marks are not visible to students until `is_published = TRUE`.
- Historical CSV data migrated without loss of attendance history.
- Role-Permission Matrix (§51) is enforced at the API layer for every capability listed, not only hidden in the UI.
- HOD/Principal can add, edit, enable/disable, and test-connect a camera end-to-end (§40.1–§40.2); the operation is rejected without a valid Room association; every camera mutation appears in `audit_log`.
- Live Camera cards render Camera Name/ID, Room Number, Section, and Online/Offline status, scoped per §40a; students receive no live-camera access.

### §56.3 Full acceptance-criteria worked examples (from the mandatory requirements set)

**A. Enrollment.** Given a student enrolls, the system stores 15 individual face encodings, 1 aggregate encoding, and corresponding facial-geometry information.

**B. Attendance Window.** Given an active class, the attendance session provides a 10-minute attendance window, with a 2-minute active observation period.

**C. Iterative Recognition.** Given 60 expected students, if 45 are reliably confirmed early, later recognition iterations prioritize unresolved students while maintaining necessary tracking/presence monitoring for the confirmed 45.

**D. Poor Frame.** Given a blurry or unusable face, the system does not blindly compare it against the gallery.

**E. Ambiguous Identity.** Given insufficient confidence, the system continues evidence accumulation or routes the case to Pending Verification.

**F. Grid.** Given a student historically appears in grid (2,2), grid history may influence confidence but cannot independently identify the student.

**G. Seat Change.** Given a student changes seats, the system updates positional history rather than treating the original seat as permanent identity evidence.

**H. Human Confirmation.** Given faculty confirms USN001, the event becomes auditable historical evidence, but does not silently modify the biometric gallery.

**I. Camera Failure.** Given the classroom camera becomes unavailable, the session is flagged, faculty is notified, manual attendance remains available, and the system does not mark everyone absent.

**J. Section Transfer.** Given a student moves from Section A to Section B, the system preserves the effective date and historical section relationship, and previous attendance remains associated with Section A.

**K. Timetable Change.** Given the timetable changes, previous attendance sessions retain their original academic context.

**L. Camera Registration.** Given HOD/Principal adds a camera, the camera is persisted, associated with a room, validated, and becomes available to authorized users only after successful configuration.

## §57. RISKS AND MITIGATIONS

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| 1080p back-row face pixel height below recognition floor | High | High | E1 confirms pixel heights before pipeline is built; quality gate drops sub-threshold observations; PV is the designed outcome for unresolvable back-row students — not a system failure |
| False positive (absent student marked present) | Medium | Very High | Conservative `HIGH_THRESHOLD`; `MIN_CONFIRMED_OBSERVATIONS` required; zero-FP acceptance criterion in E10; PV as safety valve |
| Tracker ID switch corrupts track evidence | Medium | Medium | New tracks start with zero evidence; identity re-established from scratch; short-circuiting only activates after `MIN_CONFIRMED_OBSERVATIONS` from the new track |
| Recognition model upgrade invalidates gallery | Medium | High | `model_versions` table; gallery search scoped to current model version; old embeddings preserved (`is_active=FALSE`) until gallery is regenerated |
| Duplicate sessions on scheduler restart | Medium | High | `UNIQUE(timetable_id, date)` + `ON CONFLICT DO NOTHING` |
| CCTV offline during class | Medium | Medium | `camera_health` heartbeat; immediate faculty alert; manual fallback |
| Biometric data breach | Low | Very High | Encryption at rest; audit log; access control |
| Student enrollment without consent | Low (if gate implemented) | High | `consent_given_at` gate is mandatory; enforced at API level |
| Facial geometry adds noise instead of improving accuracy | Medium | Low | β weight configurable; set β=0 if E7/E10 show geometry adds noise; no code change needed |
| Passive liveness misclassifies real faces as spoof | Low | Medium | Liveness failure discards observation, not track; track continues accumulating evidence; E8 calibrates threshold |
| Dropout model predictions misused as facts | Medium | Medium | Mandatory UI disclaimer; access restricted to authorized roles; predictions labeled as risk indicators |
| Seat-grid evidence prematurely influences identity before enough data exists | Medium | High | γ defaults to 0 (§22.5); activation gated behind E11's validated data-sufficiency threshold; structural enforcement that grid never proposes a candidate alone (§22.2) |
| Camera misconfiguration (wrong room/URL) silently corrupts context resolution | Low | High | Camera-management validation before activation (§40.1–§40.2); connectivity test required; audit-logged on every change |

## §58. FROZEN DECISIONS

These are architectural commitments that require a formal review process to change:

1. One fixed 1080p CCTV per classroom.
2. Strategy D (temporal evidence gallery matching) is the only production recognition strategy.
3. `Attendance_Session` → `Attendance_Record` as the centralized attendance data model.
4. `UNIQUE(timetable_id, date)` constraint on `Attendance_Session`.
5. Section-scoped gallery comparison.
6. Confirmed tracks exit expensive recognition; unresolved tracks are prioritized; confirmed tracks retain lightweight presence/liveness monitoring.
7. Pending Verification is mandatory and permanent.
8. False positives are worse than false negatives. Uncertainty routes to PV.
9. 15 individual + 1 representative biometric representations per student.
10. Face embedding is the primary identity signal.
11. Facial geometry is the secondary confirmation signal (β is configurable; may be 0).
12. Historical seat-grid evidence is a contextual signal only (γ configurable; may be 0); it can never independently create an identity decision.
13. Super-resolution is not on the production recognition path.
14. Unified `users` table; `Master_Student` and `Master_Faculty` are profile detail tables.
15. Derived values (CGPA, attendance_rate, assignments_submitted, past_failures) computed at query time, never stored as static columns.
16. Raw enrollment video is discarded after processing by default.
17. Biometric consent gate: `consent_given_at` must be set before any capture.
18. `model_versions` table must exist and be populated before any embedding is stored.
19. `attendance_corrections` is append-only; original records are never overwritten.
20. Shared `base.html`; chatbot mounted once at application shell.
21. Chatbot history persisted in PostgreSQL.
22. Role authorization enforced at the API layer.
23. No separate attendance tables per section/class/date/semester.
24. YOLO detects persons, not faces; face localization is a separate subsequent stage.
25. Track IDs are temporary per-session identifiers; student USN assignment is the output of the evidence engine.
26. YOLO tracking does not constitute liveness evidence by itself.
27. Seat/grid position is never primary identity evidence and never overrides contradictory embedding evidence.
28. Facial geometry does not identify a substantially occluded face.
29. One camera per classroom; multiple independent classroom cameras at the system level; no cross-camera identity fusion, ever.
30. Camera → Room → Timetable → Section → Subject → Faculty → Attendance Session resolution is fully dynamic and database-driven; no hard-coded room numbers or camera URLs.
31. The attendance window is 10 minutes total, containing a 2-minute active observation phase — never documented or implemented as "2 minutes total."
32. Camera add/edit/enable/disable is HOD/Principal-only and audit-logged.
33. Faculty confirmation of a Pending Verification case never silently modifies the biometric gallery.

## §59. DECISIONS REQUIRING EXPERIMENTAL VALIDATION

| Decision | Calibrating experiment |
|---|---|
| Camera mount position (within 1080p constraint) | E1 |
| Minimum face pixel height for quality gate | E1 |
| Recognition model: ArcFace vs. AdaFace | E2 |
| Optimal N (gallery size) | E3a |
| Representative embedding method | E3b |
| Temporal aggregation algorithm | E4 |
| `HIGH_THRESHOLD`, `LOW_THRESHOLD` | E4 |
| `MIN_CONFIRMED_OBSERVATIONS` | E4 |
| Contradiction threshold (max candidate flips before PV) | E4 |
| Frame sampling interval | E5 |
| Facial geometry weight β | E7 |
| Passive liveness model inclusion | E8 |
| Face detector: SCRFD vs. alternatives | E6 |
| Tracker: ByteTrack vs. BoT-SORT | E9 |
| YOLO model variant | E9 |
| Preprocessing pipeline (denoising, etc.) | E6 |
| Historical seat-grid weight γ and activation threshold | E11 |

## §60. FUTURE ENHANCEMENTS

`[FUTURE]` — Intentionally excluded from V1 activation (though, where noted, schema/pipeline exist in V1). Listed to preserve product intent for future phases.

| Enhancement | Activation condition |
|---|---|
| Historical seat-grid evidence — full production weighting (γ > 0) | Schema and pipeline hooks are V1 (§22); γ activation gated behind Experiment E11's validated data-sufficiency threshold — not deferred architecturally, only deferred in production weight |
| 4K camera support | If institution upgrades hardware; pipeline is camera-agnostic above the frame-ingestion layer |
| Dual-camera option (with cross-camera ReID) | If E1/E2 demonstrate 1080p single-camera is inadequate and the institution can fund the additional engineering work — explicitly out of scope for the current architecture (§4, §10) |
| SGPA/CGPA formula activation | After institution provides official grading formula and grade point scale |
| Dropout model retraining on institutional data | After one full cohort's outcomes are available |
| Super-resolution (experimental only) | Only if E6 unexpectedly shows benefit without false-positive increase; never load-bearing |
| Mobile application | V2 scope |
| Real-time occupancy dashboard | V2 scope |
| Guest lecture / workshop sessions | After core timetable attendance is stable |
| Lab/practical specific attendance rules | After theory-session attendance is stable |
| Multi-campus deployment | After single-campus is validated |
| Attendance export to external systems | V2 scope based on institution integration requirements |

---

**END OF DOCUMENT**

Smart Attendance & Academic ERP — Final PRD v5.0
Supersedes: PRD v4.0, v3.0, v2.0, Architecture Decision Document v1.0, all prior architecture reviews

This document is ready for use as the implementation baseline for BRAIN.md, DECISIONS.md, PROJECT_CONTEXT.md, and TODO.md generation.
