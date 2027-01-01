import cv2
import numpy as np
from typing import Optional, Tuple, List
from faceattend.core import config


class FaceProcessor:
    def __init__(self):
        self.detector = None
        self.recognizer = None
        self.models_loaded = False
        self.load_models()

    def load_models(self) -> bool:
        try:
            if not config.YUNET_MODEL.exists() or not config.SFACE_MODEL.exists():
                print(f"Models missing in {config.MODELS_DIR}")
                return False
            self.detector = cv2.FaceDetectorYN.create(
                str(config.YUNET_MODEL), "", (320, 320),
                score_threshold=0.7, nms_threshold=0.3, top_k=5000
            )
            self.recognizer = cv2.FaceRecognizerSF.create(str(config.SFACE_MODEL), "")
            self.models_loaded = True
            return True
        except Exception as e:
            print(f"Model load error: {e}")
            return False

    def detect_faces(self, frame: np.ndarray) -> Optional[np.ndarray]:
        if not self.models_loaded or frame is None:
            return None
        h, w = frame.shape[:2]
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(frame)
        return faces

    def yaw_ratio(self, face: np.ndarray) -> float:
        try:
            le_x, re_x = float(face[4]), float(face[6])
            nose_x = float(face[8])
            eye_mid = (le_x + re_x) / 2.0
            eye_dist = abs(re_x - le_x) + 1e-6
            return config.POSE_SIGN * ((nose_x - eye_mid) / eye_dist)
        except Exception:
            return 0.0

    def classify_pose(self, face: np.ndarray) -> str:
        y = self.yaw_ratio(face)
        a = abs(y)
        if a < 0.10:
            return "front"
        if a < 0.24:
            return "left_angled" if y < 0 else "right_angled"
        if a < 0.62:
            return "left_side" if y < 0 else "right_side"
        return "too_far"

    def check_quality(self, frame: np.ndarray, face: np.ndarray, allow_turn: bool = True) -> Tuple[bool, str]:
        x, y, w, h = face[:4].astype(int)
        conf = float(face[14]) if len(face) > 14 else 1.0
        if conf < 0.7:
            return False, "Low confidence"
        if w < config.MIN_FACE_SIZE or h < config.MIN_FACE_SIZE:
            return False, "Face too small"
        fh, fw = frame.shape[:2]
        if w > fw * config.MAX_FACE_SIZE_RATIO or h > fh * config.MAX_FACE_SIZE_RATIO:
            return False, "Face too large"
        margin = 10
        if x < margin or y < margin or (x + w) > (fw - margin) or (y + h) > (fh - margin):
            return False, "Too close to edge"

        x1, y1 = max(0, x), max(0, y)
        x2, y2 = min(fw, x + w), min(fh, y + h)
        face_roi = frame[y1:y2, x1:x2]
        if face_roi.size == 0:
            return False, "Invalid ROI"

        gray = cv2.cvtColor(face_roi, cv2.COLOR_BGR2GRAY)
        sharpness = cv2.Laplacian(gray, cv2.CV_64F).var()
        if sharpness < config.MIN_SHARPNESS:
            return False, "Blurry"
        brightness = float(np.mean(gray))
        if brightness < config.MIN_BRIGHTNESS:
            return False, "Too dark"
        if brightness > config.MAX_BRIGHTNESS:
            return False, "Too bright"

        if not allow_turn and abs(self.yaw_ratio(face)) > config.MAX_YAW_RATIO:
            return False, "Face turned"
        if allow_turn and abs(self.yaw_ratio(face)) > 0.75:
            return False, "Face turned too far"
        return True, "OK"

    def extract_feature(self, frame: np.ndarray, face: np.ndarray) -> Optional[np.ndarray]:
        try:
            aligned = self.recognizer.alignCrop(frame, face)
            feature = self.recognizer.feature(aligned)
            vec = feature.flatten().astype(np.float32)
            if vec.shape[0] != 128 or np.any(np.isnan(vec)) or np.any(np.isinf(vec)):
                return None
            return vec
        except Exception:
            return None

    def is_near_duplicate(self, new_vec: np.ndarray, existing: List[np.ndarray]) -> bool:
        for old in existing:
            sim = np.dot(new_vec, old) / (np.linalg.norm(new_vec) * np.linalg.norm(old) + 1e-8)
            if sim > config.DUPLICATE_COSINE_THRESHOLD:
                return True
        return False

    def crop_thumb(self, frame: np.ndarray, face: np.ndarray, size: int = 72):
        x, y, w, h = face[:4].astype(int)
        fh, fw = frame.shape[:2]
        x1, y1 = max(0, x), max(0, y)
        x2, y2 = min(fw, x + w), min(fh, y + h)
        roi = frame[y1:y2, x1:x2]
        if roi.size == 0:
            return None
        rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)
        return cv2.resize(rgb, (size, size))