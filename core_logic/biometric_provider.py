from abc import ABC, abstractmethod
from typing import List, Dict, Any

class BiometricModelProvider(ABC):
    @abstractmethod
    def detect_faces(self, frame) -> List[Dict[str, Any]]:
        pass
        
    @abstractmethod
    def evaluate_quality(self, face_crop) -> float:
        pass
        
    @abstractmethod
    def extract_embedding(self, face_crop) -> List[float]:
        pass
        
    @abstractmethod
    def extract_geometry(self, face_crop) -> List[float]:
        pass

    @abstractmethod
    def get_model_metadata(self) -> Dict[str, Any]:
        pass

class PendingBiometricProvider(BiometricModelProvider):
    """
    A safe pending provider used because E2 (ArcFace vs AdaFace) is NOT finalized.
    This prevents accidental use of an unapproved model or fake padding.
    """
    def detect_faces(self, frame) -> List[Dict[str, Any]]:
        # For pipeline testing, we can simulate face detection using OpenCV Haar Cascades
        # just to allow frame selection to work, but NOT biometric extraction.
        import cv2
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, 1.1, 4)
        return [{"bbox": (x, y, w, h), "confidence": 1.0} for (x, y, w, h) in faces]

    def evaluate_quality(self, face_crop) -> float:
        # Dummy quality check for structural testing
        return 0.85

    def extract_embedding(self, face_crop) -> List[float]:
        raise NotImplementedError("Biometric model is pending E2. Cannot generate fake 512-D embeddings.")

    def extract_geometry(self, face_crop) -> List[float]:
        raise NotImplementedError("Biometric model is pending E2. Cannot generate geometry.")

    def get_model_metadata(self) -> Dict[str, Any]:
        return {
            "name": "PENDING_E2_MODEL_SELECTION",
            "version": "pending",
            "embedding_dimensions": 512,
            "status": "unavailable"
        }
