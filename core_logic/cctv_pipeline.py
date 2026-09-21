import cv2
import numpy as np
import time
import os
import collections
import threading
import queue
import uuid
import csv
from ultralytics import YOLO
import insightface
from core_logic.face_embedding import ArcFaceEmbedder
from core_logic.face_upscaler import FaceUpscaler
from core_logic.db import db, StudentsEncoding, MasterStudent
from flask import current_app

# --- CONFIGURATION PARAMETERS ---
CCTV_SOURCE = "http://10.103.55.161:8080/video"

DISTANT_FACE_ENABLED = True
DISTANT_FACE_MIN_SIZE = 10
NATIVE_FACE_MIN_SIZE = 30
MAX_DISTANT_OBSERVATIONS = 5

DISTANT_MATCH_THRESHOLD = 0.50
DISTANT_AMBIGUITY_MARGIN = 0.08
DISTANT_CONFIRMATION_OBSERVATIONS = 3

PADDING_RATIO = 0.5
MIN_PADDING = 15
MAX_PADDING = 50

UPSCALE_ENABLED = True
UPSCALE_FACTOR = 4

PERSON_CROP_PADDING = 30
FACE_DETECTOR_INPUT_SIZE = (640, 640)
FACE_DETECTOR_THRESHOLD = 0.4

MIN_FACE_WIDTH = 10  
MIN_FACE_HEIGHT = 10
BLUR_THRESHOLD = 30.0     
BRIGHTNESS_MIN = 20
BRIGHTNESS_MAX = 235

FACE_MATCH_THRESHOLD = 0.45
AMBIGUITY_MARGIN = 0.05

RECOGNITION_INTERVAL_FRAMES = 5
TRACK_STABILITY_FRAMES = 3
TRACK_CACHE_TTL = 3.0           
LOST_TRACK_REASSOCIATION_TTL = 1.0  
RECOGNITION_COOLDOWN_SECONDS = 5.0 

YOLO_DUPLICATE_IOU_THRESH = 0.85 

# --- EXPERIMENT CONFIGURATION ---
EXPERIMENT_ENABLED = True
EXPERIMENTAL_GROUND_TRUTH_USN = "1AM23CI085"  # Manually set to the USN of the person being tested
EXPERIMENT_MIN_FACE_SIZE = 10
EXPERIMENT_MAX_FACE_SIZE = 40
EXPERIMENT_UPSCALE_FACTOR = 4
EXPERIMENT_BUFFER_SIZE = 5
EXPERIMENT_MAX_JOBS = 32
EXPERIMENT_OUTPUT_CSV = "data/experiments/far_face_native_vs_upscaled.csv"
# ---------------------------------------------

def get_quality_band(size):
    if size < 10: return "UNUSABLE"
    if size < 20: return "VERY_WEAK"
    if size < 30: return "DISTANT"
    if size < 40: return "USABLE"
    if size < 60: return "GOOD"
    return "EXCELLENT"

def compute_iou(boxA, boxB):
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])
    interArea = max(0, xB - xA) * max(0, yB - yA)
    boxAArea = (boxA[2] - boxA[0]) * (boxA[3] - boxA[1])
    boxBArea = (boxB[2] - boxB[0]) * (boxB[3] - boxB[1])
    iou = interArea / float(boxAArea + boxBArea - interArea + 1e-5)
    return iou

class PerformanceTracker:
    def __init__(self):
        self.lock = threading.Lock()
        self.bins = {
            '<10px': {'obs': 0, 'attempts': 0, 'succ': 0, 'unk': 0, 'sim': 0.0, 'native': 0, 'upscaled': 0},
            '10-20px': {'obs': 0, 'attempts': 0, 'succ': 0, 'unk': 0, 'sim': 0.0, 'native': 0, 'upscaled': 0},
            '20-30px': {'obs': 0, 'attempts': 0, 'succ': 0, 'unk': 0, 'sim': 0.0, 'native': 0, 'upscaled': 0},
            '30-40px': {'obs': 0, 'attempts': 0, 'succ': 0, 'unk': 0, 'sim': 0.0, 'native': 0, 'upscaled': 0},
            '40-60px': {'obs': 0, 'attempts': 0, 'succ': 0, 'unk': 0, 'sim': 0.0, 'native': 0, 'upscaled': 0},
            '60+px': {'obs': 0, 'attempts': 0, 'succ': 0, 'unk': 0, 'sim': 0.0, 'native': 0, 'upscaled': 0}
        }
        self.distant_jobs_submitted = 0
        self.distant_jobs_completed = 0
        self.distant_jobs_dropped = 0
        self.distant_jobs_discarded = 0
        self.reassociations = 0
        self.duplicates_suppressed = 0
        
    def get_bin(self, w):
        if w < 10: return '<10px'
        if w < 20: return '10-20px'
        if w < 30: return '20-30px'
        if w < 40: return '30-40px'
        if w < 60: return '40-60px'
        return '60+px'
        
    def record_obs(self, size):
        with self.lock:
            self.bins[self.get_bin(size)]['obs'] += 1
            
    def record_attempt(self, size, identity, score, mode):
        b = self.get_bin(size)
        with self.lock:
            self.bins[b]['attempts'] += 1
            if identity is None or identity.startswith("UNKNOWN") or identity.startswith("UNRESOLVED"):
                self.bins[b]['unk'] += 1
            else:
                self.bins[b]['succ'] += 1
                self.bins[b]['sim'] += score
                if mode == "NATIVE": self.bins[b]['native'] += 1
                elif "UPSCALED" in mode or "PROVISIONAL" in mode: self.bins[b]['upscaled'] += 1
                
    def record_event(self, event):
        with self.lock:
            if event == 'dist_submitted': self.distant_jobs_submitted += 1
            elif event == 'dist_completed': self.distant_jobs_completed += 1
            elif event == 'dist_dropped': self.distant_jobs_dropped += 1
            elif event == 'dist_discarded': self.distant_jobs_discarded += 1
            elif event == 'reassociation': self.reassociations += 1
            elif event == 'dup_suppressed': self.duplicates_suppressed += 1

    def print_report(self):
        with self.lock:
            print("\n========== FACE METRICS ==========")
            print(f"Tracking: {self.reassociations} re-associations, {self.duplicates_suppressed} dup IDs suppressed")
            print(f"Experiment Jobs: {self.distant_jobs_submitted} sub, {self.distant_jobs_completed} cmp, {self.distant_jobs_dropped} drp")
            for b, s in self.bins.items():
                if s['obs'] == 0: continue
                print(f"\n{b}")
                print(f"Observations: {s['obs']} | Attempts: {s['attempts']}")
                print(f"Successful: {s['succ']} | Unknown: {s['unk']}")
                avg_sim = s['sim'] / s['succ'] if s['succ'] > 0 else 0
                print(f"Average similarity: {avg_sim:.3f}")
                print(f"Native recognitions: {s['native']}")
                print(f"Upscaled recognitions: {s['upscaled']}")
            print("===================================\n")

global_tracker = PerformanceTracker()

class TrackState:
    def __init__(self, track_id):
        self.track_id = track_id
        self.generation_id = str(uuid.uuid4())
        self.first_seen = time.time()
        self.last_seen = time.time()
        self.frames_seen = 0
        
        self.identity_history = collections.deque(maxlen=30)  
        self.distant_history = collections.deque(maxlen=30)
        
        self.distant_buffer = []  
        self.distant_job_pending = False
        self.distant_attempt_count = 0
        self.last_distant_attempt = 0.0
        
        self.current_identity = "UNKNOWN"
        self.current_similarity = 0.0
        self.current_margin = 0.0
        self.last_recognition_time = 0.0
        
        self.last_bbox = None
        self.bbox_history = collections.deque(maxlen=10) 
        self.last_face_metrics = None
        self.last_reason = None
        self.mode = "UNKNOWN"
        self.upscaled_size = None
        self.obs_count = 0
        
        # Experiment tracking
        self.experiment_buffer = []
        self.experiment_job_pending = False

class CCTVPipeline:
    def __init__(self, camera_source=0):
        self.camera_source = camera_source
        self.yolo_model = None
        self.scrfd_model = None
        self.arcface_embedder = None
        self.upscaler = None
        
        self.master_gallery = {}  
        self.tracks = {}   
        self.tracks_lock = threading.Lock()
        
        self.initialized = False
        self.ai_worker_running = False
        
        # We replace the distant_queue with experiment_queue
        self.experiment_queue = queue.Queue(maxsize=EXPERIMENT_MAX_JOBS)
        self.experiment_worker_thread = None
        
        self.last_latencies = {
            'capture': 0.0,
            'yolo': 0.0,
            'scrfd': 0.0,
            'arcface': 0.0,
            'upscaler': 0.0,
            'distant_scrfd': 0.0,
            'distant_arcface': 0.0,
            'distant_wait': 0.0,
            'total_ai': 0.0
        }
        self.ai_fps = 0.0
        self.ai_frame_count = 0
        
        if EXPERIMENT_ENABLED:
            os.makedirs(os.path.dirname(EXPERIMENT_OUTPUT_CSV), exist_ok=True)
            write_header = not os.path.exists(EXPERIMENT_OUTPUT_CSV)
            self.csv_file = open(EXPERIMENT_OUTPUT_CSV, mode='a', newline='')
            self.csv_writer = csv.writer(self.csv_file)
            if write_header:
                self.csv_writer.writerow([
                    "timestamp", "track_id", "ground_truth", "face_bucket", "original_face_width", "original_face_height",
                    "native_top1_usn", "native_sim", "native_top2_usn", "native_second_sim", "native_margin", "native_scrfd_conf", "native_quality", "native_correct", "native_processing_ms",
                    "up_top1_usn", "up_sim", "up_top2_usn", "up_second_sim", "up_margin", "up_scrfd_conf", "up_quality", "up_correct", "up_processing_ms",
                    "sim_gain", "margin_gain", "native_face_width", "native_face_height", "up_face_width", "up_face_height",
                    "experiment_status", "failure_reason"
                ])
            self.csv_lock = threading.Lock()

    def initialize_models(self):
        if self.initialized: return
            
        print("[CCTV] Initializing YOLOv8n Person Detector...")
        self.yolo_model = YOLO('yolov8n.pt')
        
        print("[CCTV] Initializing SCRFD Face Detector...")
        buffalo_path = os.path.expanduser('~/.insightface/models/buffalo_l/det_10g.onnx')
        if not os.path.exists(buffalo_path): buffalo_path = os.path.expanduser('~/insightface/models/buffalo_l/det_10g.onnx')
            
        try:
            self.scrfd_model = insightface.model_zoo.get_model(buffalo_path, providers=['CPUExecutionProvider'])
            self.scrfd_model.prepare(ctx_id=0, input_size=FACE_DETECTOR_INPUT_SIZE)
            self.scrfd_model.det_thresh = FACE_DETECTOR_THRESHOLD
        except Exception as e:
            print(f"[CCTV] Failed to load SCRFD: {e}")
            self.scrfd_model = None

        print("[CCTV] Initializing ArcFace Embedder...")
        self.arcface_embedder = ArcFaceEmbedder.get_instance()
        
        print("[CCTV] Initializing FaceUpscaler...")
        self.upscaler = FaceUpscaler(method="fsrcnn", scale=EXPERIMENT_UPSCALE_FACTOR)
        self.upscaler.initialize()
        
        self.load_master_gallery()
        
        if EXPERIMENTAL_GROUND_TRUTH_USN == "YOUR_USN" or not EXPERIMENTAL_GROUND_TRUTH_USN:
            print("[CCTV][WARNING] EXPERIMENTAL_GROUND_TRUTH_USN is not set correctly. Accuracy metrics cannot be calculated.")
            
        self.initialized = True
        print("[CCTV] Models and Gallery Initialized.")

    def load_master_gallery(self):
        self.master_gallery.clear()
        try:
            records = StudentsEncoding.query.filter_by(is_active=True).all()
            for r in records:
                if r.embedding is None: continue
                emb = np.array(r.embedding, dtype=np.float32)
                if r.usn not in self.master_gallery:
                    self.master_gallery[r.usn] = []
                self.master_gallery[r.usn].append(emb)
        except Exception as e:
            print(f"[CCTV] Database unavailable: {e}")

    def evaluate_face_quality(self, crop):
        h, w = crop.shape[:2]
        size = min(w, h)
        if size < MIN_FACE_WIDTH:
            return False, {"w": w, "h": h, "size": size}, "FACE_TOO_SMALL"
            
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
        brightness = np.mean(gray)
        
        metrics = {"w": w, "h": h, "size": size, "blur": blur_score, "bright": brightness, "band": get_quality_band(size)}
        return True, metrics, "good"

    def match_against_gallery(self, embedding, gallery):
        if not gallery: return None, 0.0, None, 0.0, 0.0
        student_scores = {}
        for usn, embeddings in gallery.items():
            similarities = [np.dot(embedding, enc) for enc in embeddings]
            student_scores[usn] = float(np.max(similarities))
            
        if not student_scores: return None, 0.0, None, 0.0, 0.0
        sorted_students = sorted(student_scores.items(), key=lambda x: x[1], reverse=True)
        best_usn, best_score = sorted_students[0]
        second_usn, second_score = sorted_students[1] if len(sorted_students) > 1 else (None, 0.0)
        margin = best_score - second_score
        return best_usn, best_score, second_usn, second_score, margin

    def _resolve_history(self, history, threshold, margin_thresh):
        if not history: return None, 0.0, 0.0, 0
        votes, max_sim, max_margin = {}, {}, {}
        for usn, score, margin in history:
            if usn is None or score < threshold or margin < margin_thresh: continue
            votes[usn] = votes.get(usn, 0) + 1
            max_sim[usn] = max(max_sim.get(usn, 0), score)
            max_margin[usn] = max(max_margin.get(usn, 0), margin)
        if not votes: return None, 0.0, 0.0, 0
        best_usn = max(votes.items(), key=lambda x: x[1])[0]
        return best_usn, max_sim[best_usn], max_margin[best_usn], votes[best_usn]

    def update_track_identity(self, track_state):
        if track_state.frames_seen < TRACK_STABILITY_FRAMES:
            track_state.current_identity = "UNKNOWN"
            track_state.last_reason = "IDENTIFYING..."
            return
            
        n_id, n_sim, n_mar, n_votes = self._resolve_history(track_state.identity_history, FACE_MATCH_THRESHOLD, AMBIGUITY_MARGIN)
        if n_id is not None:
            track_state.current_identity = n_id
            track_state.current_similarity = n_sim
            track_state.current_margin = n_mar
            track_state.mode = "NATIVE"
            return
            
        track_state.current_identity = "UNRESOLVED"
        track_state.mode = "UNRESOLVED"

    def filter_yolo_duplicates(self, boxes, ids):
        keep_indices = []
        for i in range(len(boxes)):
            keep = True
            for j in keep_indices:
                if compute_iou(boxes[i], boxes[j]) > YOLO_DUPLICATE_IOU_THRESH:
                    keep = False
                    break
            if keep: keep_indices.append(i)
        return [boxes[i] for i in keep_indices], [ids[i] for i in keep_indices]

    def reassociate_track(self, new_track_id, box, current_time):
        best_candidate_id, best_iou = None, 0.0
        for tid, ts in self.tracks.items():
            if tid == new_track_id: continue
            if 0 < current_time - ts.last_seen < LOST_TRACK_REASSOCIATION_TTL and ts.last_bbox is not None:
                iou = compute_iou(box, ts.last_bbox)
                if iou > 0.3 and iou > best_iou:
                    best_iou, best_candidate_id = iou, tid
                        
        if best_candidate_id is not None:
            old_ts = self.tracks[best_candidate_id]
            new_ts = TrackState(new_track_id)
            new_ts.generation_id, new_ts.first_seen, new_ts.frames_seen = old_ts.generation_id, old_ts.first_seen, old_ts.frames_seen
            new_ts.identity_history = old_ts.identity_history
            new_ts.current_identity, new_ts.mode, new_ts.last_recognition_time = old_ts.current_identity, old_ts.mode, old_ts.last_recognition_time
            old_ts.last_seen = 0 
            global_tracker.record_event('reassociation')
            return new_ts
        return TrackState(new_track_id)

    def enforce_student_exclusivity(self, current_time):
        claims = {}
        for tid, ts in self.tracks.items():
            if current_time - ts.last_seen > TRACK_CACHE_TTL: continue
            if ts.current_identity in ["UNKNOWN", "UNRESOLVED"] or "DUPLICATE" in ts.current_identity: continue
            usn = ts.current_identity
            if usn not in claims: claims[usn] = []
            claims[usn].append(ts)
            
        for usn, competing_tracks in claims.items():
            if len(competing_tracks) > 1:
                global_tracker.record_event('dup_suppressed')
                sorted_tracks = sorted(competing_tracks, key=lambda ts: (3 if ts.mode == "NATIVE" else 0, ts.current_similarity, ts.frames_seen), reverse=True)
                for loser in sorted_tracks[1:]:
                    loser.current_identity = "DUPLICATE_CLAIM"
                    loser.mode = "UNKNOWN"
                    loser.last_reason = "SUPPRESSED"

    def _ai_worker_loop(self, camera):
        print("[CCTV] AI Worker Thread started.")
        while self.ai_worker_running:
            t_cap_start = time.perf_counter()
            ret, frame = camera.read()
            cap_latency = (time.perf_counter() - t_cap_start) * 1000
            if not ret or frame is None:
                time.sleep(0.01)
                continue
            try:
                self.process_ai(frame, cap_latency)
            except Exception as e:
                print(f"[CCTV] AI Worker Error: {e}")
                time.sleep(0.5)
        print("[CCTV] AI Worker Thread stopped.")

    def _experiment_worker_loop(self):
        print("[CCTV] Experiment Worker Thread started.")
        while self.ai_worker_running:
            try:
                job = self.experiment_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            
            t_wait = (time.perf_counter() - job['perf_counter']) * 1000
            crop = job['original_crop']
            metrics = job['metrics']
            n_res = job['native_results']
            
            # --- UPSCALED PATH (Experiment) ---
            t_up = time.perf_counter()
            up_crop = self.upscaler.upscale(crop)
            l_up = (time.perf_counter() - t_up) * 1000
            
            t_s = time.perf_counter()
            up_faces, _ = self.scrfd_model.detect(up_crop, max_num=1)
            l_s = (time.perf_counter() - t_s) * 1000
            
            up_res = {
                'up_top1_usn': None, 'up_sim': 0.0, 'up_top2_usn': None, 'up_second_sim': 0.0, 'up_margin': 0.0,
                'up_scrfd_conf': 0.0, 'up_quality': "good", 'up_correct': False, 'up_processing_ms': 0.0,
                'up_face_width': 0, 'up_face_height': 0, 'experiment_status': 'UPSCALED_SUCCESS', 'failure_reason': ''
            }
            
            if up_faces is not None and len(up_faces) > 0:
                fx1, fy1, fx2, fy2, conf = up_faces[0]
                up_res['up_scrfd_conf'] = conf
                fx1, fy1, fx2, fy2 = map(int, [fx1, fy1, fx2, fy2])
                up_face_crop = up_crop[max(0, fy1):fy2, max(0, fx1):fx2]
                up_res['up_face_width'] = up_face_crop.shape[1]
                up_res['up_face_height'] = up_face_crop.shape[0]
                
                t_arc = time.perf_counter()
                embedding = self.arcface_embedder.generate_embedding(up_crop)
                l_arc = (time.perf_counter() - t_arc) * 1000
                
                if embedding is not None:
                    # Full gallery matching as requested
                    top1, sim1, top2, sim2, margin = self.match_against_gallery(embedding, self.master_gallery)
                    up_res.update({
                        'up_top1_usn': top1, 'up_sim': sim1, 'up_top2_usn': top2, 'up_second_sim': sim2, 'up_margin': margin,
                        'up_correct': top1 == EXPERIMENTAL_GROUND_TRUTH_USN
                    })
                else:
                    up_res.update({'experiment_status': 'UPSCALED_EMBEDDING_FAILED', 'failure_reason': 'embedding_failed'})
            else:
                up_res.update({'experiment_status': 'UPSCALED_NO_FACE', 'failure_reason': 'redetection_failed'})
                
            up_res['up_processing_ms'] = l_up + l_s + l_arc
            
            sim_gain = up_res['up_sim'] - n_res['native_sim']
            margin_gain = up_res['up_margin'] - n_res['native_margin']
            
            if up_res['experiment_status'] == 'UPSCALED_SUCCESS' and n_res['native_status'] != 'NATIVE_SUCCESS':
                exp_status = 'NATIVE_FAILED_UPSCALED_SUCCESS'
            elif up_res['experiment_status'] != 'UPSCALED_SUCCESS' and n_res['native_status'] == 'NATIVE_SUCCESS':
                exp_status = 'NATIVE_SUCCESS_UPSCALED_FAILED'
            elif up_res['experiment_status'] != 'UPSCALED_SUCCESS' and n_res['native_status'] != 'NATIVE_SUCCESS':
                exp_status = 'BOTH_FAILED'
            else:
                exp_status = 'BOTH_SUCCESS'
            
            row = [
                job['timestamp'], job['track_id'], EXPERIMENTAL_GROUND_TRUTH_USN, global_tracker.get_bin(metrics['size']),
                metrics['w'], metrics['h'],
                n_res['native_top1_usn'], n_res['native_sim'], n_res['native_top2_usn'], n_res['native_second_sim'], n_res['native_margin'],
                n_res['native_scrfd_conf'], n_res['native_quality'], n_res['native_correct'], n_res['native_processing_ms'],
                up_res['up_top1_usn'], up_res['up_sim'], up_res['up_top2_usn'], up_res['up_second_sim'], up_res['up_margin'],
                up_res['up_scrfd_conf'], up_res['up_quality'], up_res['up_correct'], up_res['up_processing_ms'],
                sim_gain, margin_gain, n_res['native_face_width'], n_res['native_face_height'], up_res['up_face_width'], up_res['up_face_height'],
                exp_status, f"N:{n_res['failure_reason']} U:{up_res['failure_reason']}"
            ]
            
            with self.csv_lock:
                self.csv_writer.writerow(row)
                self.csv_file.flush()
                
            global_tracker.record_event('dist_completed')
            
            self.last_latencies['distant_wait'] = t_wait
            self.last_latencies['upscaler'] = l_up
            self.last_latencies['distant_scrfd'] = l_s
            self.last_latencies['distant_arcface'] = l_arc
            
            with self.tracks_lock:
                if job['track_id'] in self.tracks:
                    ts = self.tracks[job['track_id']]
                    if ts.generation_id == job['track_generation']:
                        ts.experiment_job_pending = False
                        
                        # Add experimental debug string for display
                        if up_res['experiment_status'] == 'UPSCALED_SUCCESS' and n_res['native_status'] == 'NATIVE_SUCCESS':
                            ts.last_reason = f"Exp| N:{n_res['native_sim']:.2f} U:{up_res['up_sim']:.2f} G:{sim_gain:+.2f}"

        print("[CCTV] Experiment Worker Thread stopped.")

    def process_ai(self, frame, cap_latency):
        self.ai_frame_count += 1
        t_start = time.perf_counter()
        
        self.last_latencies['capture'] = cap_latency
        self.last_latencies['yolo'] = 0.0
        self.last_latencies['scrfd'] = 0.0
        self.last_latencies['arcface'] = 0.0
        
        t_yolo = time.perf_counter()
        results = self.yolo_model.track(frame, classes=[0], tracker="bytetrack.yaml", persist=True, verbose=False)
        self.last_latencies['yolo'] = (time.perf_counter() - t_yolo) * 1000
        
        current_time = time.time()
        
        if not results or not results[0].boxes or results[0].boxes.id is None:
            with self.tracks_lock:
                self.tracks = {tid: ts for tid, ts in self.tracks.items() if current_time - ts.last_seen < TRACK_CACHE_TTL}
            self.last_latencies['total_ai'] = (time.perf_counter() - t_start) * 1000
            self.ai_fps = 1000.0 / self.last_latencies['total_ai'] if self.last_latencies['total_ai'] > 0 else 0.0
            return

        raw_boxes = results[0].boxes.xyxy.cpu().numpy()
        raw_ids = results[0].boxes.id.int().cpu().tolist()
        boxes, track_ids = self.filter_yolo_duplicates(raw_boxes, raw_ids)
        
        updates = []
        with self.tracks_lock:
            for box, track_id in zip(boxes, track_ids):
                if track_id not in self.tracks:
                    self.tracks[track_id] = self.reassociate_track(track_id, box, current_time)
                ts = self.tracks[track_id]
                ts.last_seen = current_time
                ts.frames_seen += 1
                ts.last_bbox = box
                ts.bbox_history.append(box)
                updates.append({
                    'track_id': track_id, 'box': box, 'frames_seen': ts.frames_seen,
                    'current_identity': ts.current_identity, 'last_recognition_time': ts.last_recognition_time,
                    'experiment_job_pending': ts.experiment_job_pending
                })

        recognition_results = []
        for up in updates:
            tid, box, frames_seen, current_identity, last_rec_time, exp_pending = up['track_id'], up['box'], up['frames_seen'], up['current_identity'], up['last_recognition_time'], up['experiment_job_pending']
            
            needs_recognition = False
            if frames_seen >= TRACK_STABILITY_FRAMES:
                if current_identity in ["UNKNOWN", "UNRESOLVED", "DUPLICATE_CLAIM"]: needs_recognition = True
                elif current_time - last_rec_time > RECOGNITION_COOLDOWN_SECONDS: needs_recognition = True
                    
            if needs_recognition:
                x1, y1, x2, y2 = map(int, box)
                h_frame, w_frame = frame.shape[:2]
                px1 = max(0, x1 - PERSON_CROP_PADDING)
                py1 = max(0, y1 - PERSON_CROP_PADDING)
                px2 = min(w_frame, x2 + PERSON_CROP_PADDING)
                py2 = min(h_frame, y2 + PERSON_CROP_PADDING)
                
                person_crop = frame[py1:py2, px1:px2]
                if person_crop.size > 0:
                    t_scrfd = time.perf_counter()
                    face_bboxes = None
                    try: face_bboxes, _ = self.scrfd_model.detect(person_crop, max_num=1, metric='default')
                    except: pass
                    l_scrfd = (time.perf_counter() - t_scrfd) * 1000
                    self.last_latencies['scrfd'] += l_scrfd
                    
                    native_res = {
                        'native_top1_usn': None, 'native_sim': 0.0, 'native_top2_usn': None, 'native_second_sim': 0.0, 'native_margin': 0.0,
                        'native_scrfd_conf': 0.0, 'native_quality': "good", 'native_correct': False, 'native_processing_ms': 0.0,
                        'native_face_width': 0, 'native_face_height': 0, 'native_status': 'NATIVE_SUCCESS', 'failure_reason': ''
                    }
                    
                    if face_bboxes is not None and len(face_bboxes) > 0:
                        fx1, fy1, fx2, fy2, conf = face_bboxes[0]
                        native_res['native_scrfd_conf'] = conf
                        fx1, fy1, fx2, fy2 = map(int, [fx1, fy1, fx2, fy2])
                        face_crop = person_crop[max(0, fy1):fy2, max(0, fx1):fx2]
                        native_res['native_face_width'] = face_crop.shape[1]
                        native_res['native_face_height'] = face_crop.shape[0]
                    else:
                        face_crop = person_crop
                        conf = 0.0
                        native_res.update({'native_status': 'NATIVE_NO_FACE', 'failure_reason': 'redetection_failed'})
                        
                    if face_crop.size > 0:
                        is_usable, metrics, reason = self.evaluate_face_quality(face_crop)
                        global_tracker.record_obs(metrics['size'])
                        native_res['native_quality'] = reason
                        
                        rec_data = {'track_id': tid, 'time': current_time, 'metrics': metrics, 'reason': reason, 
                                    'identity': None, 'score': 0.0, 'margin': 0.0, 'path': 'NONE', 'native_res': native_res}
                                    
                        if is_usable:
                            # NATIVE PATH for ALL faces >= 10px (Control Path)
                            t_arc = time.perf_counter()
                            embedding = self.arcface_embedder.generate_embedding(person_crop)
                            l_arc = (time.perf_counter() - t_arc) * 1000
                            self.last_latencies['arcface'] += l_arc
                            native_res['native_processing_ms'] = l_scrfd + l_arc
                            
                            if embedding is not None:
                                top1, sim1, top2, sim2, margin = self.match_against_gallery(embedding, self.master_gallery)
                                native_res.update({
                                    'native_top1_usn': top1, 'native_sim': sim1, 'native_top2_usn': top2, 'native_second_sim': sim2, 'native_margin': margin,
                                    'native_correct': top1 == EXPERIMENTAL_GROUND_TRUTH_USN
                                })
                                # Explicitly record EVERY native attempt for fixing metrics bug
                                global_tracker.record_attempt(metrics['size'], top1, sim1, "NATIVE")
                                
                                # Production logic: only use native result if >= 30px
                                if metrics['size'] >= NATIVE_FACE_MIN_SIZE:
                                    rec_data.update({'reason': 'good', 'identity': top1, 'score': sim1, 'margin': margin, 'path': 'NATIVE'})
                            else:
                                native_res.update({'native_status': 'NATIVE_EMBEDDING_FAILED', 'failure_reason': 'embedding_failed'})

                            # ASYNC EXPERIMENTAL PATH (10-40px faces only)
                            if EXPERIMENT_ENABLED and EXPERIMENT_MIN_FACE_SIZE <= metrics['size'] <= EXPERIMENT_MAX_FACE_SIZE:
                                if not exp_pending:
                                    rec_data.update({'path': 'BUFFER_EXPERIMENT', 'original_crop': person_crop.copy()})
                        
                        recognition_results.append(rec_data)

        with self.tracks_lock:
            for res in recognition_results:
                tid = res['track_id']
                if tid not in self.tracks: continue
                ts = self.tracks[tid]
                ts.last_face_metrics = res['metrics']
                
                path = res['path']
                if path == 'NATIVE':
                    ts.last_recognition_time = res['time']
                    ts.last_reason = res['reason']
                    ts.identity_history.append((res['identity'], res['score'], res['margin']))
                    self.update_track_identity(ts)
                    
                elif path == 'BUFFER_EXPERIMENT':
                    if not ts.experiment_job_pending:
                        ts.experiment_buffer.append({
                            'original_crop': res['original_crop'], 'metrics': res['metrics'], 'native_res': res['native_res']
                        })
                        if len(ts.experiment_buffer) >= EXPERIMENT_BUFFER_SIZE:
                            # Submit the best crop for paired experiment
                            best_job = max(ts.experiment_buffer, key=lambda x: (x['metrics']['size'], -x['metrics']['blur']))
                            try:
                                self.experiment_queue.put_nowait({
                                    'track_id': tid, 'track_generation': ts.generation_id,
                                    'original_crop': best_job['original_crop'], 'metrics': best_job['metrics'], 'native_results': best_job['native_res'],
                                    'timestamp': current_time, 'perf_counter': time.perf_counter()
                                })
                                ts.experiment_job_pending = True
                                global_tracker.record_event('dist_submitted')
                            except queue.Full:
                                global_tracker.record_event('dist_dropped')
                            ts.experiment_buffer = [] 
                else:
                    ts.last_reason = res['reason']
                    self.update_track_identity(ts)
                    
            self.tracks = {tid: ts for tid, ts in self.tracks.items() if current_time - ts.last_seen < TRACK_CACHE_TTL}
            self.enforce_student_exclusivity(current_time)

        if self.ai_frame_count % 150 == 0:
            global_tracker.print_report()

        self.last_latencies['total_ai'] = (time.perf_counter() - t_start) * 1000
        self.ai_fps = 1000.0 / self.last_latencies['total_ai'] if self.last_latencies['total_ai'] > 0 else 0.0

    def annotate_frame(self, frame, display_fps, frame_age):
        tracks_snapshot = []
        with self.tracks_lock:
            for ts in self.tracks.values():
                if ts.last_bbox is not None and time.time() - ts.last_seen < 0.5:
                    tracks_snapshot.append({
                        'track_id': ts.track_id, 'bbox': ts.last_bbox, 'frames_seen': ts.frames_seen,
                        'current_identity': ts.current_identity, 'current_similarity': ts.current_similarity,
                        'current_margin': ts.current_margin, 'metrics': ts.last_face_metrics,
                        'reason': ts.last_reason, 'mode': ts.mode,
                        'obs': len(ts.identity_history),
                        'experiment_pending': ts.experiment_job_pending
                    })
        
        for ts in tracks_snapshot:
            x1, y1, x2, y2 = map(int, ts['bbox'])
            color = (255, 0, 0) if ts['frames_seen'] >= TRACK_STABILITY_FRAMES else (128, 128, 128)
            
            lines = []
            state = "CONFIRMED" if ts['frames_seen'] >= TRACK_STABILITY_FRAMES else "TENTATIVE"
            lines.append(f"Track: {ts['track_id']} | {state}")
            
            if ts['metrics']:
                m = ts['metrics']
                lines.append(f"Face: {m['w']}x{m['h']} px")
                lines.append(f"Quality: {m.get('band', 'UNKNOWN')}")
                
            mode = ts['mode']
            if mode not in ["UNKNOWN", "UNRESOLVED"]:
                lines.append(f"Mode: {mode}")
                lines.append(f"Identity: {ts['current_identity']}")
                lines.append(f"Match: {ts['current_similarity']:.2f}")
                lines.append(f"Margin: {ts['current_margin']:.2f}")
                lines.append(f"Obs: {ts['obs']}")
            else:
                lines.append("Mode: NATIVE")
                    
                if ts['experiment_pending']:
                    lines.append(f"A/B EXP: PROCESSING...")
                else:
                    lines.append(f"Status: {ts['current_identity']}")
                    if ts['reason']:
                        lines.append(f"Reason: {ts['reason']}")
            
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.45
            thickness = 1
            pad = 5
            line_spacing = 4
            
            max_w = 0
            total_h = pad
            line_heights = []
            for line in lines:
                (tw, th), _ = cv2.getTextSize(line, font, font_scale, thickness)
                max_w = max(max_w, tw)
                total_h += th + line_spacing
                line_heights.append(th)
                
            panel_w = max_w + (pad * 2)
            panel_h = total_h + pad
            frame_h, frame_w = frame.shape[:2]
            
            px = x1
            py = y1 - panel_h - 5
            
            if py < 0:
                py = y2 + 5
                if py + panel_h > frame_h:
                    py = max(0, y1)
                    px = x2 + 5
                    if px + panel_w > frame_w:
                        px = x1 - panel_w - 5
            
            px = max(0, min(px, frame_w - panel_w))
            py = max(0, min(py, frame_h - panel_h))
            
            overlay = frame.copy()
            cv2.rectangle(overlay, (px, py), (px + panel_w, py + panel_h), (0, 0, 0), -1)
            cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
            
            if "DUPLICATE_CLAIM" in ts['current_identity']:
                color = (0, 0, 255) 
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            
            curr_y = py + pad
            for idx, line in enumerate(lines):
                curr_y += line_heights[idx]
                text_color = (0, 255, 0) if "Identity:" in line or "Match:" in line else (0, 255, 255)
                if "UNKNOWN" in line or "UNRESOLVED" in line or "Reason:" in line and "Exp|" not in line: text_color = (0, 165, 255)
                if "Exp|" in line: text_color = (255, 20, 147) # Deep Pink for debug
                if "PROCESSING..." in line: text_color = (255, 165, 0) 
                if "DUPLICATE" in line: text_color = (0, 0, 255)
                cv2.putText(frame, line, (px + pad, curr_y), font, font_scale, text_color, thickness)
                curr_y += line_spacing

        l = self.last_latencies
        cv2.putText(frame, f"Disp FPS: {display_fps:.1f} | AI FPS: {self.ai_fps:.1f}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        cv2.putText(frame, f"Age: {frame_age:.1f}ms | Main AI: {l['total_ai']:.1f}ms (Y: {l['yolo']:.1f} S: {l['scrfd']:.1f} A: {l['arcface']:.1f})", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        cv2.putText(frame, f"Exp Job wait: {l['distant_wait']:.1f}ms | Exp AI: {l['upscaler']+l['distant_scrfd']+l['distant_arcface']:.1f}ms (U: {l['upscaler']:.1f} S: {l['distant_scrfd']:.1f} A: {l['distant_arcface']:.1f})", (10, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        return frame

def get_camera_source():
    if CCTV_SOURCE == "PHONE_STREAM_URL" or not CCTV_SOURCE: return 0
    return CCTV_SOURCE

class ThreadedCamera:
    def __init__(self, source):
        self.cap = cv2.VideoCapture(source)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.ret = False
        self.frame = None
        self.last_frame_time = time.time()
        self.running = True
        self.lock = threading.Lock()
        
        if self.cap.isOpened():
            self.ret, self.frame = self.cap.read()
            self.last_frame_time = time.time()
            self.thread = threading.Thread(target=self._update, daemon=True)
            self.thread.start()

    def _update(self):
        while self.running:
            ret, frame = self.cap.read()
            t = time.time()
            with self.lock:
                self.ret = ret
                if ret:
                    self.frame = frame
                    self.last_frame_time = t
            if not ret: time.sleep(0.01)

    def read(self):
        with self.lock:
            if self.frame is None: return self.ret, None
            return self.ret, self.frame.copy()

    def get_frame_age_ms(self):
        with self.lock: return (time.time() - self.last_frame_time) * 1000

    def release(self):
        self.running = False
        if hasattr(self, 'thread'): self.thread.join(timeout=1.0)
        self.cap.release()

def generate_cctv_mjpeg(app_context):
    with app_context:
        source = get_camera_source()
        pipeline = CCTVPipeline(camera_source=source)
        pipeline.initialize_models()
        
        camera = ThreadedCamera(source)
        if not camera.cap.isOpened():
            camera.release()
            yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + b'' + b'\r\n')
            return

        pipeline.ai_worker_running = True
        
        ai_thread = threading.Thread(target=pipeline._ai_worker_loop, args=(camera,), daemon=True)
        distant_thread = threading.Thread(target=pipeline._experiment_worker_loop, daemon=True)
        
        ai_thread.start()
        distant_thread.start()

        display_frame_count = 0
        disp_fps = 0.0
        
        try:
            while True:
                t_disp_start = time.perf_counter()
                ret, frame = camera.read()
                frame_age = camera.get_frame_age_ms()
                
                if not ret or frame is None:
                    time.sleep(0.03)
                    continue
                
                processed_frame = pipeline.annotate_frame(frame, disp_fps, frame_age)
                ret, jpeg = cv2.imencode('.jpg', processed_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                
                if ret: yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
                
                display_frame_count += 1
                total_disp_latency = (time.perf_counter() - t_disp_start) * 1000
                disp_fps = 1000.0 / total_disp_latency if total_disp_latency > 0 else 0
                
                elapsed = time.perf_counter() - t_disp_start
                if elapsed < 0.033: time.sleep(0.033 - elapsed)
                    
        finally:
            pipeline.ai_worker_running = False
            ai_thread.join(timeout=2.0)
            distant_thread.join(timeout=2.0)
            camera.release()
            if hasattr(pipeline, 'csv_file') and not pipeline.csv_file.closed:
                pipeline.csv_file.close()
