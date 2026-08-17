import os
import tempfile
import base64
import numpy as np
import cv2
import time
import face_recognition
from collections import deque
from flask import session as flask_session
from core_logic.face_embedding import ArcFaceEmbedder
from core_logic.face_geometry import extract_geometry_features_v1
from core_logic.db import db, EnrollmentSession, StudentsEncoding, MasterStudent
from core_logic.pose_estimator import LandmarkPoseEstimator

# Configurable Constants
STABILITY_REQUIRED_FRAMES = 3
MIN_FACE_SIZE_RATIO = 0.22
MIN_BRIGHTNESS = 40.0
MAX_BRIGHTNESS = 220.0
MIN_BLUR_SCORE = 45.0

# Configurable constants for uploaded profile images (context-specific)
PROFILE_MIN_FACE_SIZE_RATIO = 0.15
PROFILE_MIN_BRIGHTNESS = 40.0
PROFILE_MAX_BRIGHTNESS = 220.0
PROFILE_MIN_BLUR_SCORE = 30.0
PROFILE_MIN_RESOLUTION = 200

CHECKPOINT_SEQUENCE = ['FRONT', 'LEFT', 'RIGHT', 'UP', 'DOWN']

# Centralized configurable pose thresholds
POSE_THRESHOLDS = {
    'FRONT_LR_MIN': 0.75,
    'FRONT_LR_MAX': 1.35,
    'FRONT_UD_MIN': 1.7,
    'FRONT_UD_MAX': 2.7,
    'LEFT_LR_MIN': 1.55,
    'RIGHT_LR_MAX': 0.65,
    'UP_UD_MIN': 2.8,
    'DOWN_UD_MAX': 1.6,
    
    # Transition ranges (empirical)
    'TRANSITION_FRONT_LEFT_LR_MIN': 1.35,
    'TRANSITION_FRONT_LEFT_LR_MAX': 1.55,
    'TRANSITION_LEFT_RIGHT_LR_MIN': 0.65,
    'TRANSITION_LEFT_RIGHT_LR_MAX': 1.55,
    'TRANSITION_RIGHT_UP_UD_MIN': 2.3,
    'TRANSITION_RIGHT_UP_UD_MAX': 2.8,
    'TRANSITION_UP_DOWN_UD_MIN': 1.6,
    'TRANSITION_UP_DOWN_UD_MAX': 2.0
}

def get_active_checkpoint(session_id: int) -> str:
    """
    Reconstructs the active checkpoint state machine progress from completed database rows.
    """
    from flask import session as flask_session
    retry_target = flask_session.get('retry_target')
    if retry_target and retry_target in CHECKPOINT_SEQUENCE:
        return retry_target

    encodings = StudentsEncoding.query.filter_by(enrollment_session_id=session_id).all()
    completed = [enc.pose_label.upper() for enc in encodings]
    
    for checkpoint in CHECKPOINT_SEQUENCE:
        if checkpoint not in completed:
            return checkpoint
    return 'COMPLETED'

def is_valid_transition_pose(active_checkpoint: str, ratio_lr: float, ratio_ud: float) -> bool:
    """
    Verifies if the face pose lies in the expected transition window between the
    previous checkpoint and the active checkpoint.
    """
    if active_checkpoint == 'LEFT': # transitioning FRONT -> LEFT
        return POSE_THRESHOLDS['TRANSITION_FRONT_LEFT_LR_MIN'] < ratio_lr <= POSE_THRESHOLDS['TRANSITION_FRONT_LEFT_LR_MAX']
    elif active_checkpoint == 'RIGHT': # transitioning LEFT -> RIGHT
        return POSE_THRESHOLDS['TRANSITION_LEFT_RIGHT_LR_MIN'] <= ratio_lr <= POSE_THRESHOLDS['TRANSITION_LEFT_RIGHT_LR_MAX']
    elif active_checkpoint == 'UP': # transitioning RIGHT -> UP
        return POSE_THRESHOLDS['TRANSITION_RIGHT_UP_UD_MIN'] < ratio_ud <= POSE_THRESHOLDS['TRANSITION_RIGHT_UP_UD_MAX']
    elif active_checkpoint == 'DOWN': # transitioning UP -> DOWN
        return POSE_THRESHOLDS['TRANSITION_UP_DOWN_UD_MIN'] <= ratio_ud <= POSE_THRESHOLDS['TRANSITION_UP_DOWN_UD_MAX']
    return False

def get_transition_labels(active_checkpoint: str):
    """
    Returns the source and target pose labels for the active transition.
    """
    if active_checkpoint == 'LEFT':
        return 'front', 'left'
    elif active_checkpoint == 'RIGHT':
        return 'left', 'right'
    elif active_checkpoint == 'UP':
        return 'right', 'up'
    elif active_checkpoint == 'DOWN':
        return 'up', 'down'
    return 'other', 'other'

def validate_profile_image(img):
    """
    Validates a student's uploaded profile image for biometric eligibility:
    1. Check dimensions/resolution.
    2. Exactly one face detected.
    3. Face is sufficiently large relative to image size.
    4. Brightness is acceptable.
    5. Blur is below rejection threshold.
    """
    h, w = img.shape[:2]
    if h < PROFILE_MIN_RESOLUTION or w < PROFILE_MIN_RESOLUTION:
        return False, "Please upload a photo with higher resolution."

    face_locations = face_recognition.face_locations(img)
    if len(face_locations) == 0:
        return False, "Could not detect a face. Please upload a clearer photo."
    if len(face_locations) > 1:
        return False, "Multiple faces detected. Please upload a photo containing only you."
        
    top, right, bottom, left = face_locations[0]
    face_height = bottom - top
    face_size_ratio = face_height / h
    if face_size_ratio < PROFILE_MIN_FACE_SIZE_RATIO:
        return False, "Please upload a clearer photo where your face is more visible."
        
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mean_brightness = gray.mean()
    if mean_brightness < PROFILE_MIN_BRIGHTNESS or mean_brightness > PROFILE_MAX_BRIGHTNESS:
        return False, "Please ensure your face is clearly lit and visible."
        
    face_crop = gray[top:bottom, left:right]
    if face_crop.size == 0:
        return False, "Face crop empty."
    blur_score = cv2.Laplacian(face_crop, cv2.CV_64F).var()
    if blur_score < PROFILE_MIN_BLUR_SCORE:
        return False, "Please upload a sharper photo."
        
    return True, "Success"

def validate_and_save_frame(request, enroll_session: EnrollmentSession):
    """
    Processes a single frame:
    1. Decode frame from base64.
    2. Validate face size, brightness, blur, and landmarks.
    3. Estimate pose and verify it matches the active checkpoint.
    4. Track stability (stored transiently in Flask session).
    5. Save the highest-quality candidate to StudentsEncoding on checkpoint completion.
    6. Collect optional transition candidates during checkpoint transitions.
    """
    active_checkpoint = get_active_checkpoint(enroll_session.id)
    if active_checkpoint == 'COMPLETED':
        return {"status": "success", "message": "Biometric capture already completed.", "state": "completed"}

    # 1. Decode Frame
    frame_data = request.form.get('frame')
    if not frame_data:
        return {"status": "error", "message": "Camera connection lost", "reason": "missing_frame"}
        
    try:
        if ',' in frame_data:
            frame_data = frame_data.split(',')[1]
        img_bytes = base64.b64decode(frame_data)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    except Exception:
        return {"status": "error", "message": "Frame decode failed. Please try again.", "reason": "decode_failed"}
        
    if img is None:
        return {"status": "error", "message": "Frame decode failed. Please try again.", "reason": "decode_failed"}

    # 2. Face Detection
    face_locations = face_recognition.face_locations(img)
    if len(face_locations) == 0:
        reset_stability()
        return {"status": "error", "message": "Face not detected. Position your face in the center.", "reason": "face_not_detected"}
    if len(face_locations) > 1:
        reset_stability()
        return {"status": "error", "message": "Multiple faces detected. Please ensure only one person is in frame.", "reason": "multiple_faces"}

    # 3. Face Size check
    top, right, bottom, left = face_locations[0]
    face_height = bottom - top
    img_height = img.shape[0]
    face_size_ratio = face_height / img_height
    
    if face_size_ratio < MIN_FACE_SIZE_RATIO:
        reset_stability()
        return {"status": "error", "message": "Move closer to the camera.", "reason": "face_too_small"}

    # 4. Brightness check
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mean_brightness = gray.mean()
    if mean_brightness < MIN_BRIGHTNESS:
        reset_stability()
        return {"status": "error", "message": "Improve lighting (too dark).", "reason": "too_dark"}
    if mean_brightness > MAX_BRIGHTNESS:
        reset_stability()
        return {"status": "error", "message": "Avoid strong direct light (too bright).", "reason": "too_bright"}

    # 5. Blur check
    face_crop = gray[top:bottom, left:right]
    if face_crop.size == 0:
        reset_stability()
        return {"status": "error", "message": "Face crop empty.", "reason": "empty_crop"}
    blur_score = cv2.Laplacian(face_crop, cv2.CV_64F).var()
    if blur_score < MIN_BLUR_SCORE:
        reset_stability()
        return {"status": "error", "message": "Hold still (image blurry).", "reason": "too_blurry"}

    # 6. Landmarks check – optional for transition candidates
    landmarks_list = face_recognition.face_landmarks(img, face_locations=face_locations)
    if len(landmarks_list) == 0:
        # No landmarks detected – acceptable for transition candidates
        landmarks = None
    else:
        landmarks = landmarks_list[0]

    # 7. Pose Estimation & Match (optional for checkpoints)
    pose_res = None
    if landmarks is not None:
        estimator = LandmarkPoseEstimator()
        pose_res = estimator.estimate_pose(landmarks)
        
        # Calculate yaw and pitch ratios for possible transition validation
        left_eye_x = sum(p[0] for p in landmarks['left_eye']) / len(landmarks['left_eye'])
        right_eye_x = sum(p[0] for p in landmarks['right_eye']) / len(landmarks['right_eye'])
        nose_tip_x, nose_tip_y = landmarks['nose_tip'][2]
        dist_left = abs(nose_tip_x - left_eye_x)
        dist_right = abs(nose_tip_x - right_eye_x)
        if dist_left == 0: dist_left = 1.0
        if dist_right == 0: dist_right = 1.0
        ratio_lr = dist_left / dist_right
        
        y_bridge_bottom = landmarks['nose_bridge'][-1][1]
        chin_y = landmarks['chin'][8][1]
        dist_nose_chin = abs(chin_y - y_bridge_bottom)
        eye_y = (sum(p[1] for p in landmarks['left_eye']) / len(landmarks['left_eye']) + sum(p[1] for p in landmarks['right_eye']) / len(landmarks['right_eye'])) / 2
        dist_nose_eye = abs(nose_tip_y - eye_y)
        if dist_nose_eye == 0: dist_nose_eye = 1.0
        ratio_ud = dist_nose_chin / dist_nose_eye
    else:
        # No landmarks – cannot compute pose, treat as potential transition candidate
        ratio_lr = None
        ratio_ud = None

    # Determine if current frame matches the active checkpoint pose
    pose_match = False
    if landmarks is not None and pose_res is not None and pose_res.pose_label.upper() == active_checkpoint:
        pose_match = True

    if not pose_match:
        reset_stability()
        # Store as transition candidate (accept any face orientation)
        from_pose, to_pose = get_transition_labels(active_checkpoint)
        
        temp_dir = os.path.join('data', 'temp_enrollment')
        os.makedirs(temp_dir, exist_ok=True)
        file_path = os.path.join(temp_dir, f"temp_trans_{enroll_session.id}_{from_pose}_{to_pose}_{int(time.time()*1000)}.jpg")
        cv2.imwrite(file_path, img)
        
        candidates = flask_session.get('transition_candidates', {
            "front_left": [],
            "left_right": [],
            "right_up": [],
            "up_down": []
        })
        if not isinstance(candidates, dict):
            candidates = {
                "front_left": [],
                "left_right": [],
                "right_up": [],
                "up_down": []
            }
        transition_key = f"{from_pose}_{to_pose}"
        if transition_key in candidates:
            candidates[transition_key].append({
                'file_path': file_path,
                'quality': blur_score,
                'from': from_pose,
                'to': to_pose
            })
            # Keep top 5 highest quality candidates
            candidates[transition_key] = sorted(candidates[transition_key], key=lambda x: x['quality'], reverse=True)[:5]
        flask_session['transition_candidates'] = candidates
        
        # Provide user guidance message
        if active_checkpoint == 'FRONT':
            msg = "Look directly at the camera"
        elif active_checkpoint == 'LEFT':
            msg = "Turn your head slowly to the LEFT"
        elif active_checkpoint == 'RIGHT':
            msg = "Turn your head slowly to the RIGHT"
        elif active_checkpoint == 'UP':
            msg = "Slowly look UP"
        elif active_checkpoint == 'DOWN':
            msg = "Slowly look DOWN"
        else:
            msg = "Processing..."
        return {"status": "error", "message": msg, "reason": "pose_mismatch"}

    # 8. Temporal Stability & Best-Frame selection
    last_checkpoint = flask_session.get('last_checkpoint')
    if last_checkpoint != active_checkpoint:
        flask_session['last_checkpoint'] = active_checkpoint
        flask_session['stable_count'] = 0
        flask_session['best_frame_quality'] = 0.0

    stable_count = flask_session.get('stable_count', 0) + 1
    best_quality = flask_session.get('best_frame_quality', 0.0)
    
    # Save the highest quality frame during stability sequence
    temp_dir = os.path.join('data', 'temp_enrollment')
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, f"best_{active_checkpoint.lower()}_{enroll_session.id}.jpg")
    if blur_score > best_quality:
        cv2.imwrite(temp_path, img)
        flask_session['best_frame_quality'] = blur_score
        
    flask_session['stable_count'] = stable_count
    
    print(f"[BIOMETRIC] Checkpoint: {active_checkpoint} | Stable Count: {stable_count}/{STABILITY_REQUIRED_FRAMES} | Quality: {blur_score:.2f}")

    if stable_count >= STABILITY_REQUIRED_FRAMES:
        # Checkpoint Accepted
        # Write to Students_Encoding using existing schema (nullable embeddings)
        existing_enc = StudentsEncoding.query.filter_by(
            enrollment_session_id=enroll_session.id,
            pose_label=active_checkpoint.lower()
        ).first()
        
        if not existing_enc:
            new_encoding = StudentsEncoding(
                usn=enroll_session.usn,
                enrollment_session_id=enroll_session.id,
                model_version_id=enroll_session.model_version_id,
                pose_label=active_checkpoint.lower(),
                is_representative=False,
                quality_score=flask_session.get('best_frame_quality', blur_score),
                is_active=False  # Keep inactive until final completion
            )
            db.session.add(new_encoding)
            db.session.commit()
            
        # Transient files are deliberately NOT deleted here. They will be processed in process_capture.
        flask_session.pop('retry_target', None)
        flask_session['stable_count'] = 0
        flask_session['best_frame_quality'] = 0.0
        next_checkpoint = get_active_checkpoint(enroll_session.id)
        print(f"[BIOMETRIC] {active_checkpoint} checkpoint completed. Moving to {next_checkpoint}.")
        
        return {
            "status": "success",
            "message": f"{active_checkpoint} checkpoint completed!",
            "completed_checkpoint": active_checkpoint,
            "next_checkpoint": next_checkpoint
        }
    else:
        return {
            "status": "progress",
            "message": f"Hold still... {stable_count}/{STABILITY_REQUIRED_FRAMES}",
            "stable_count": stable_count
        }

def reset_stability():
    """
    Resets the transient frame-level stability count upon validation failure.
    """
    flask_session['stable_count'] = 0
    flask_session['best_frame_quality'] = 0.0

def process_capture(request, enroll_session: EnrollmentSession):
    """
    Performs final consistency check once all five checkpoints are captured.
    Saves up to 2 transition candidates, cleaning up all intermediate files.
    Updates MasterStudent.enrollment_status = 'enrolled' and EnrollmentSession.status = 'completed'.
    """
    encodings = StudentsEncoding.query.filter_by(enrollment_session_id=enroll_session.id).all()
    completed_poses = [enc.pose_label for enc in encodings]
    
    expected_poses = [p.lower() for p in CHECKPOINT_SEQUENCE]
    missing_poses = [p for p in expected_poses if p not in completed_poses]
    
    if len(missing_poses) > 0:
        return {
            "status": "error",
            "message": f"Cannot complete enrollment. Missing checkpoints: {', '.join(missing_poses).upper()}"
        }
        
    # Check that student USN exists
    student = MasterStudent.query.filter_by(usn=enroll_session.usn).first()
    if not student:
        return {"status": "error", "message": f"Student with USN {enroll_session.usn} not found."}
        
    try:
        # 1. Validate Transition Candidates Count
        candidates = flask_session.get('transition_candidates', {})
        if not isinstance(candidates, dict):
            candidates = {
                "front_left": [],
                "left_right": [],
                "right_up": [],
                "up_down": []
            }
            
        required_transitions = ["front_left", "left_right", "right_up", "up_down"]
        
        for t_key in required_transitions:
            t_list = candidates.get(t_key, [])
            if len(t_list) < 2:
                target_checkpoint = t_key.split('_')[1].upper() # 'LEFT', 'RIGHT', 'UP', 'DOWN'
                
                # Operate entirely on temporary workspace, do not modify StudentsEncoding
                flask_session['retry_target'] = target_checkpoint
                flask_session.modified = True
                
                # Clear candidates for this transition group
                candidates[t_key] = []
                flask_session['transition_candidates'] = candidates
                
                # Clean up any files left for this specific transition path
                for item in t_list:
                    if os.path.exists(item['file_path']):
                        try:
                            os.remove(item['file_path'])
                        except OSError:
                            pass
                            
                return {
                    "status": "error",
                    "message": f"Transition {t_key.replace('_', ' -> ')} has insufficient valid frames ({len(t_list)}/2). Retrying this transition...",
                    "reason": "insufficient_transition_candidates",
                    "retry_checkpoint": target_checkpoint.upper()
                }
                
        # 2. Collect all 14 frames for E2 biometric extraction
        frames_to_process = []
        
        # Profile image
        from flask import current_app
        if student.profile_image_path:
            if student.profile_image_path.startswith('/static/'):
                resolved_profile_path = os.path.join(current_app.root_path, student.profile_image_path.lstrip('/'))
            else:
                resolved_profile_path = student.profile_image_path
                
            print(f"[ENROLLMENT] enroll_session_id = {enroll_session.id}")
            print(f"[ENROLLMENT] profile_image_path = {student.profile_image_path}")
            print(f"[ENROLLMENT] resolved_profile_path = {resolved_profile_path}")
            print(f"[ENROLLMENT] profile_exists = {os.path.exists(resolved_profile_path)}")
            
            if os.path.exists(resolved_profile_path):
                frames_to_process.append({
                    'pose': 'uploaded_image',
                    'path': resolved_profile_path,
                    'quality': 1.0,
                    'is_representative': True
                })
            else:
                raise Exception(f"Profile image not found at physical path: {resolved_profile_path}")
        else:
            raise Exception("Profile image path is null or empty.")
            
        # Checkpoints
        temp_dir = os.path.join('data', 'temp_enrollment')
        for ckpt in expected_poses:
            ckpt_path = os.path.join(temp_dir, f"best_{ckpt}_{enroll_session.id}.jpg")
            if os.path.exists(ckpt_path):
                frames_to_process.append({
                    'pose': ckpt,
                    'path': ckpt_path,
                    'quality': 1.0,  # Or retrieve from session if we saved it, but 1.0 is fine as placeholder
                    'is_representative': False
                })
            else:
                raise Exception(f"Missing checkpoint file: {ckpt_path}")
                
        # Transitions (Top 2 per group)
        t_count = 0
        for t_key in required_transitions:
            t_list = sorted(candidates.get(t_key, []), key=lambda x: x['quality'], reverse=True)[:2]
            for item in t_list:
                frames_to_process.append({
                    'pose': f"additional_{t_key}",
                    'path': item['file_path'],
                    'quality': item['quality'],
                    'is_representative': False
                })
                t_count += 1
                
        print(f"[ENROLLMENT] checkpoint_count = 5")
        print(f"[ENROLLMENT] transition_count = {t_count}")
                
        if len(frames_to_process) != 14:
            raise Exception(f"Expected 14 frames, found {len(frames_to_process)}")
            
        # 3. Process each frame (Embeddings + Geometry)
        embedder = ArcFaceEmbedder.get_instance()
        
        for frame in frames_to_process:
            try:
                img = cv2.imread(frame['path'])
                if img is None:
                    raise Exception(f"Failed to read image for pose {frame['pose']}")
                    
                embedding = embedder.generate_embedding(img)
                if embedding is None:
                    raise Exception(f"Could not generate embedding for pose {frame['pose']}. Ensure exactly one face is visible.")
                    
                geometry = extract_geometry_features_v1(img)
                if geometry is None:
                    if frame['pose'].startswith('additional_'):
                        print(f"[BIOMETRIC] Geometry extraction unavailable for transition pose {frame['pose']}. Graceful fallback to NULL.")
                        geometry = None
                    else:
                        raise Exception(f"Could not extract geometry for pose {frame['pose']}.")
            except Exception as fe:
                db.session.rollback()
                return {"status": "error", "message": f"Database completion error: {str(fe)}", "failed_pose": frame['pose']}
                
            if frame['pose'] == 'uploaded_image' or frame['pose'].startswith('additional_'):
                # Insert new record for profile image and transitions
                new_enc = StudentsEncoding(
                    usn=enroll_session.usn,
                    enrollment_session_id=enroll_session.id,
                    model_version_id=enroll_session.model_version_id,
                    pose_label=frame['pose'],
                    is_representative=frame['is_representative'],
                    quality_score=frame['quality'],
                    embedding=embedding,
                    geometry_features=geometry,
                    is_active=True
                )
                db.session.add(new_enc)
            else:
                # Update existing checkpoint record
                enc_record = StudentsEncoding.query.filter_by(
                    enrollment_session_id=enroll_session.id,
                    pose_label=frame['pose']
                ).first()
                
                if enc_record:
                    enc_record.embedding = embedding
                    enc_record.geometry_features = geometry
                    enc_record.is_active = True
                    enc_record.model_version_id = enroll_session.model_version_id
                else:
                    raise Exception(f"Missing DB record for checkpoint {frame['pose']}")
                    
        # 4. Clean up ALL temporary files (except profile image which is permanent)
        for frame in frames_to_process:
            if frame['pose'] != 'uploaded_image' and os.path.exists(frame['path']):
                try:
                    os.remove(frame['path'])
                except OSError:
                    pass
                    
        for t_key in required_transitions:
            t_list = candidates.get(t_key, [])
            for item in t_list:
                if os.path.exists(item['file_path']):
                    try:
                        os.remove(item['file_path'])
                    except OSError:
                        pass
                        
        flask_session.pop('transition_candidates', None)
        
        # 5. Final transition to complete
        enroll_session.status = 'completed'
        student.enrollment_status = 'enrolled'

            
        db.session.commit()
        print(f"[BIOMETRIC] Enrollment session {enroll_session.id} successfully completed for USN {student.usn}.")
        return {"status": "success", "message": "Biometric enrollment completed successfully!"}
    except Exception as e:
        db.session.rollback()
        return {"status": "error", "message": f"Database completion error: {str(e)}"}
