# --- mobile_camera.py (FINAL RESILIENT MJPEG PARSER) ---

import cv2
import requests
import numpy as np
import time
import threading
from requests.exceptions import RequestException

# Global variable to hold the single camera instance
_camera_instance = None

class MobileCamera:
    """
    Manages a stable, persistent MJPEG stream connection in a background thread
    with aggressive reconnection logic for the /video endpoint.
    """
    def __init__(self, stream_url):
        self.stream_url = stream_url
        self.frame = None
        self.is_running = True
        self.thread = None
        self.lock = threading.Lock()
        self.session = requests.Session() 
        
    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._update_loop)
            self.thread.daemon = True
            self.thread.start()
            
    def _update_loop(self):
        while self.is_running:
            resp = None
            try:
                resp = self.session.get(self.stream_url, stream=True, timeout=15)
                resp.raise_for_status()
                
                content_type = resp.headers.get('Content-Type', '')
                if 'boundary=' not in content_type:
                    raise ValueError("Stream headers incomplete (Missing MJPEG boundary).")
                    
                boundary = content_type.split('boundary=')[1].encode()
                buffer = b''
                
                for chunk in resp.iter_content(chunk_size=4096):
                    if not self.is_running:
                        break
                    
                    buffer += chunk
                    
                    end = buffer.find(b'\xff\xd9')
                    
                    if end != -1:
                        start = buffer.rfind(b'\xff\xd8', 0, end)
                        
                        if start != -1:
                            jpeg_bytes = buffer[start:end + 2]
                            buffer = buffer[end + 2:]
                            
                            img_array = np.frombuffer(jpeg_bytes, np.uint8)
                            new_frame = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
                            
                            if new_frame is not None:
                                with self.lock:
                                    self.frame = new_frame
                
                resp.close()
                
            except RequestException as e:
                print(f"[STREAM ERROR] Connection failed: {e}. Retrying.")
                with self.lock:
                    self.frame = None 
                time.sleep(0.5) 
            except Exception as e:
                print(f"[STREAM ERROR] Parsing failure: {e}. Retrying.")
                with self.lock:
                    self.frame = None
                time.sleep(0.5)
            finally:
                if resp: resp.close()
                time.sleep(0.1)
                
    def get_frame(self):
        with self.lock:
            return self.frame.copy() if self.frame is not None else None
            
    def stop(self):
        self.is_running = False
        if self.thread and self.thread.is_alive():
            self.thread.join()

def get_camera_instance(stream_url):
    """Singleton pattern function to manage the camera instance."""
    global _camera_instance
    if _camera_instance is None or _camera_instance.stream_url != stream_url:
        if _camera_instance and _camera_instance.is_running:
            _camera_instance.stop()
        _camera_instance = MobileCamera(stream_url)
        _camera_instance.start()
    return _camera_instance