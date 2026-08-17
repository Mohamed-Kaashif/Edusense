import math
from typing import Dict, List, Tuple

class PoseEstimationResult:
    def __init__(self, pose_label: str, yaw: float, pitch: float, roll: float, confidence: float):
        self.pose_label = pose_label
        self.yaw = yaw
        self.pitch = pitch
        self.roll = roll
        self.confidence = confidence

class PoseEstimatorInterface:
    def estimate_pose(self, landmarks: Dict[str, List[Tuple[int, int]]]) -> PoseEstimationResult:
        raise NotImplementedError("estimate_pose not implemented")

class LandmarkPoseEstimator(PoseEstimatorInterface):
    """
    Estimates head pose (front, left, right, up, down) using facial landmark coordinates.
    This implementation calculates horizontal and vertical landmark distance ratios
    to classify the head pose, remaining independent of camera mirroring.
    """
    def estimate_pose(self, landmarks: Dict[str, List[Tuple[int, int]]]) -> PoseEstimationResult:
        required_keys = ['nose_bridge', 'nose_tip', 'left_eye', 'right_eye', 'chin']
        for key in required_keys:
            if key not in landmarks or len(landmarks[key]) == 0:
                return PoseEstimationResult("other", 0.0, 0.0, 0.0, 0.0)
                
        # 1. Coordinate extraction
        nose_bridge = landmarks['nose_bridge']
        nose_tip = landmarks['nose_tip']
        left_eye = landmarks['left_eye']
        right_eye = landmarks['right_eye']
        chin = landmarks['chin']
        
        nose_tip_x, nose_tip_y = nose_tip[2]  # center of nose tip
        
        left_eye_x = sum(p[0] for p in left_eye) / len(left_eye)
        left_eye_y = sum(p[1] for p in left_eye) / len(left_eye)
        
        right_eye_x = sum(p[0] for p in right_eye) / len(right_eye)
        right_eye_y = sum(p[1] for p in right_eye) / len(right_eye)
        
        y_bridge_top = nose_bridge[0][1]
        y_bridge_bottom = nose_bridge[-1][1]
        chin_y = chin[8][1]
        
        # 2. Horizontal (Yaw) ratio
        # dist_left = nose tip to left eye (user's left eye, larger x coordinate on camera)
        dist_left = abs(nose_tip_x - left_eye_x)
        # dist_right = nose tip to right eye (user's right eye, smaller x coordinate on camera)
        dist_right = abs(nose_tip_x - right_eye_x)
        
        if dist_left == 0: dist_left = 1.0
        if dist_right == 0: dist_right = 1.0
        
        ratio_lr = dist_left / dist_right
        
        # 3. Vertical (Pitch) ratio
        bridge_len = abs(y_bridge_bottom - y_bridge_top)
        if bridge_len == 0: bridge_len = 1.0
        dist_nose_chin = abs(chin_y - y_bridge_bottom)
        
        # Average eye height
        eye_y = (left_eye_y + right_eye_y) / 2
        dist_nose_eye = abs(nose_tip_y - eye_y)
        if dist_nose_eye == 0: dist_nose_eye = 1.0
        
        ratio_ud = dist_nose_chin / dist_nose_eye
        
        # 4. Tilt (Roll) estimation
        dy = right_eye_y - left_eye_y
        dx = right_eye_x - left_eye_x
        if dx == 0: dx = 1.0
        roll = math.degrees(math.atan2(dy, abs(dx)))
        
        # Map ratios to yaw and pitch proxies
        yaw = (ratio_lr - 1.0) * 45.0
        pitch = (ratio_ud - 2.1) * 30.0
        
        # 5. Classification
        pose_label = "other"
        confidence = 1.0
        
        # Filter for high tilt roll
        if abs(roll) > 15.0:
            pose_label = "other"
            confidence = 0.5
        elif ratio_lr < 0.65:
            pose_label = "right"
        elif ratio_lr > 1.55:
            pose_label = "left"
        elif ratio_ud > 2.8:
            pose_label = "up"
        elif ratio_ud < 1.6:
            pose_label = "down"
        elif 0.75 <= ratio_lr <= 1.35 and 1.7 <= ratio_ud <= 2.7:
            pose_label = "front"
            
        return PoseEstimationResult(pose_label, yaw, pitch, roll, confidence)
