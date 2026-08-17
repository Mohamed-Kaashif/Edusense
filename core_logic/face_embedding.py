import os
import insightface
import numpy as np

class ArcFaceEmbedder:
    _instance = None
    
    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        # Initialize InsightFace with buffalo_l (which contains w600k_r50 and det_10g)
        # By default it will download the model pack to ~/.insightface/models/buffalo_l if missing.
        self.app = insightface.app.FaceAnalysis(name='buffalo_l', providers=['CPUExecutionProvider'])
        
        # We need detection and recognition. 'det' size can be standard.
        self.app.prepare(ctx_id=0, det_size=(640, 640))

    def generate_embedding(self, img_bgr):
        """
        Takes a full BGR image containing a face, runs the full InsightFace 
        pipeline (detect -> align -> embed), and returns a 512-D L2-normalized vector.
        
        Args:
            img_bgr: numpy array of the image in BGR format.
            
        Returns:
            A numpy array of shape (512,) or None if no face or multiple faces detected.
        """
        faces = self.app.get(img_bgr)
        
        # Ensure exactly one face is found
        if not faces or len(faces) != 1:
            return None
            
        face = faces[0]
        embedding = face.embedding
        
        # Confirm it's 512D
        if embedding is None or embedding.shape != (512,):
            return None
            
        # Ensure L2 normalization (InsightFace usually outputs normalized, but we ensure it)
        norm = np.linalg.norm(embedding)
        if norm > 0:
            embedding = embedding / norm
            
        return embedding.astype(np.float32)
