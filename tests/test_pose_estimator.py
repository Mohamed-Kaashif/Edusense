import pytest
from core_logic.pose_estimator import LandmarkPoseEstimator

def generate_mock_landmarks(nose_x, nose_y, chin_y, left_eye_x=67.5, right_eye_x=137.5):
    """
    Helper to generate a mock landmarks dictionary.
    """
    return {
        'nose_bridge': [(100, 50), (100, 60), (100, 70), (100, 80)],
        'nose_tip': [(90, nose_y), (95, nose_y), (nose_x, nose_y), (105, nose_y), (110, nose_y)],
        'left_eye': [(left_eye_x - 5, 45), (left_eye_x, 43), (left_eye_x + 5, 45), (left_eye_x + 5, 47), (left_eye_x, 47)],
        'right_eye': [(right_eye_x - 5, 45), (right_eye_x, 43), (right_eye_x + 5, 45), (right_eye_x + 5, 47), (right_eye_x, 47)],
        'chin': [(100, 100)] * 8 + [(100, chin_y)] + [(100, 100)] * 8
    }

def test_front_pose():
    estimator = LandmarkPoseEstimator()
    # Perfect frontal face
    landmarks = generate_mock_landmarks(nose_x=100, nose_y=85, chin_y=165)
    res = estimator.estimate_pose(landmarks)
    assert res.pose_label == 'front'
    assert -10.0 <= res.yaw <= 10.0
    assert -10.0 <= res.pitch <= 10.0

def test_left_pose():
    estimator = LandmarkPoseEstimator()
    # User turns left -> nose shifts to image-right (larger x coordinate, closer to left_eye)
    landmarks = generate_mock_landmarks(nose_x=125, nose_y=85, chin_y=165)
    res = estimator.estimate_pose(landmarks)
    assert res.pose_label == 'left'
    assert res.yaw > 0  # positive yaw -> LEFT

def test_right_pose():
    estimator = LandmarkPoseEstimator()
    # User turns right -> nose shifts to image-left (smaller x coordinate, closer to right_eye)
    landmarks = generate_mock_landmarks(nose_x=75, nose_y=85, chin_y=165)
    res = estimator.estimate_pose(landmarks)
    assert res.pose_label == 'right'
    assert res.yaw < 0  # negative yaw -> RIGHT

def test_up_pose():
    estimator = LandmarkPoseEstimator()
    # User looks up -> chin moves down relative to nose, pitch ratio increases
    landmarks = generate_mock_landmarks(nose_x=100, nose_y=85, chin_y=200)
    res = estimator.estimate_pose(landmarks)
    assert res.pose_label == 'up'
    assert res.pitch > 0

def test_down_pose():
    estimator = LandmarkPoseEstimator()
    # User looks down -> chin closer to nose, pitch ratio decreases
    landmarks = generate_mock_landmarks(nose_x=100, nose_y=85, chin_y=140)
    res = estimator.estimate_pose(landmarks)
    assert res.pose_label == 'down'
    assert res.pitch < 0
