# --- mobile_camera.py (Final, Most Robust Version) ---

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
    Manages a stable, continuous MJPEG stream connection in a background thread
    with aggressive reconnection logic.
    """
    def __init__(self, stream_url):
        self.stream_url = stream_url
        self.frame = None
        self.is_running = True
        self.thread = None
        self.lock = threading.Lock()
        
    def start(self):
        """Starts the background thread to continuously read the stream."""
        if self.thread is None:
            self.thread = threading.Thread(target=self._update_loop)
            self.thread.daemon = True
            self.thread.start()
            
    def _update_loop(self):
        """Background thread logic: continuously attempts to connect and consume the stream."""
        while self.is_running:
            resp = None
            try:
                print(f"Attempting to connect to mobile stream at {self.stream_url}...")
                
                # 1. Establish the persistent streaming connection with a short timeout
                resp = requests.get(self.stream_url, stream=True, timeout=10)
                resp.raise_for_status() # Check for 4xx/5xx errors
                
                # Extract boundary marker
                content_type = resp.headers.get('Content-Type', '')
                if 'boundary=' not in content_type:
                    raise ValueError("Stream headers incomplete (Missing MJPEG boundary).")
                    
                boundary = content_type.split('boundary=')[1].encode()
                buffer = b''
                
                # 2. Consume the stream continuously
                for chunk in resp.iter_content(chunk_size=4096):
                    if not self.is_running:
                        break
                    
                    buffer += chunk
                    
                    # Look for the JPEG end marker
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
                            
                # If connection closes normally or stream ends, exit inner loop
                resp.close()
                
            except RequestException as e:
                # Handle connection errors (timeouts, disconnects, etc.)
                print(f"Stream connection failed: {e}. Retrying immediately.")
                
            except Exception as e:
                # Handle decoding errors or unexpected failures
                print(f"Stream processing error: {e}. Retrying immediately.")
                
            finally:
                if resp:
                    resp.close()
                # Do NOT sleep long here. Force an immediate retry to maximize uptime.
                time.sleep(0.1) # A tiny sleep to prevent 100% CPU usage during rapid failure.
                
    def get_frame(self):
        """Returns the latest frame captured by the background thread."""
        with self.lock:
            return self.frame.copy() if self.frame is not None else None
            
    def stop(self):
        """Stops the background thread."""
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