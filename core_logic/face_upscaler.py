import cv2
import os
import urllib.request

class FaceUpscaler:
    def __init__(self, method="fsrcnn", scale=4):
        self.method = method.lower()
        self.scale = scale
        self.sr = cv2.dnn_superres.DnnSuperResImpl_create()
        self.initialized = False
        
    def _download_model(self):
        models_dir = os.path.expanduser('~/.insightface/models/superres')
        os.makedirs(models_dir, exist_ok=True)
        
        # We default to FSRCNN because it is extremely fast and lightweight
        if self.method == "fsrcnn":
            model_name = f"FSRCNN_x{self.scale}.pb"
            model_path = os.path.join(models_dir, model_name)
            
            if not os.path.exists(model_path):
                print(f"[Upscaler] Downloading {model_name}...")
                url = f"https://raw.githubusercontent.com/Saafke/FSRCNN_Tensorflow/master/models/{model_name}"
                urllib.request.urlretrieve(url, model_path)
                print(f"[Upscaler] Downloaded {model_name}.")
                
            return model_path
        elif self.method == "bicubic":
            return None # Use standard cv2.resize
        else:
            raise ValueError(f"Upscaler method {self.method} not implemented.")

    def initialize(self):
        if self.initialized: return
        
        model_path = self._download_model()
        if model_path:
            self.sr.readModel(model_path)
            self.sr.setModel(self.method, self.scale)
        self.initialized = True
        print(f"[Upscaler] Initialized method={self.method} scale={self.scale}x")

    def upscale(self, img_bgr):
        if not self.initialized:
            self.initialize()
            
        if self.method == "bicubic":
            h, w = img_bgr.shape[:2]
            return cv2.resize(img_bgr, (w * self.scale, h * self.scale), interpolation=cv2.INTER_CUBIC)
            
        try:
            return self.sr.upsample(img_bgr)
        except Exception as e:
            print(f"[Upscaler] Error upscaling: {e}. Falling back to bicubic.")
            h, w = img_bgr.shape[:2]
            return cv2.resize(img_bgr, (w * self.scale, h * self.scale), interpolation=cv2.INTER_CUBIC)
