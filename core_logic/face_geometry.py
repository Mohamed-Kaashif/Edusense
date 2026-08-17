import numpy as np
import face_recognition

def extract_geometry_features_v1(img, face_location=None):
    """
    Extracts a 5-dimensional pose-variant geometry vector.
    Calculates distances normalized by face bounding box width/height.
    
    Args:
        img: RGB or BGR image array.
        face_location: Optional tuple of (top, right, bottom, left). If None, detects it.
        
    Returns:
        numpy.ndarray of shape (5,) with finite values, or None if landmarks fail.
    """
    if face_location is None:
        locs = face_recognition.face_locations(img)
        if not locs:
            return None
        face_location = locs[0]
        
    landmarks_list = face_recognition.face_landmarks(img, face_locations=[face_location])
    if not landmarks_list:
        return None
        
    landmarks = landmarks_list[0]
    
    # Bounding box dimensions
    top, right, bottom, left = face_location
    face_width = abs(right - left)
    face_height = abs(bottom - top)
    
    if face_width == 0: face_width = 1.0
    if face_height == 0: face_height = 1.0

    # 1. Inter-eye distance
    left_eye = landmarks['left_eye']
    right_eye = landmarks['right_eye']
    left_eye_center = (
        sum([p[0] for p in left_eye]) / len(left_eye),
        sum([p[1] for p in left_eye]) / len(left_eye)
    )
    right_eye_center = (
        sum([p[0] for p in right_eye]) / len(right_eye),
        sum([p[1] for p in right_eye]) / len(right_eye)
    )
    inter_eye_dist = np.sqrt((left_eye_center[0] - right_eye_center[0])**2 + (left_eye_center[1] - right_eye_center[1])**2)
    v1 = inter_eye_dist / face_width

    # 2. Nose-to-mouth distance
    nose_tip = landmarks['nose_tip'][2]  # center of nose tip
    top_lip = landmarks['top_lip'][3]    # top center of top lip
    nose_mouth_dist = np.sqrt((nose_tip[0] - top_lip[0])**2 + (nose_tip[1] - top_lip[1])**2)
    v2 = nose_mouth_dist / face_height

    # 3. Mouth width
    mouth_left = landmarks['top_lip'][0]
    mouth_right = landmarks['top_lip'][6]
    mouth_width = np.sqrt((mouth_left[0] - mouth_right[0])**2 + (mouth_left[1] - mouth_right[1])**2)
    v3 = mouth_width / face_width

    # 4. Left eye to nose distance
    left_eye_nose_dist = np.sqrt((left_eye_center[0] - nose_tip[0])**2 + (left_eye_center[1] - nose_tip[1])**2)
    v4 = left_eye_nose_dist / face_width

    # 5. Right eye to nose distance
    right_eye_nose_dist = np.sqrt((right_eye_center[0] - nose_tip[0])**2 + (right_eye_center[1] - nose_tip[1])**2)
    v5 = right_eye_nose_dist / face_width

    vector = np.array([v1, v2, v3, v4, v5], dtype=np.float32)
    # Ensure finite
    np.nan_to_num(vector, copy=False, nan=0.0, posinf=0.0, neginf=0.0)
    
    return vector
