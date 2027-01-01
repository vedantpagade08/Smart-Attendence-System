import time
import threading
import queue
import numpy as np
from datetime import datetime
from typing import Dict, Optional, List
from zoneinfo import ZoneInfo

from faceattend.core.camera_manager import camera_manager
from faceattend.core.face_processor import FaceProcessor
from faceattend.core.database import DatabaseManager
from faceattend.core import config

TZ = ZoneInfo(config.TIMEZONE)


def now_kolkata() -> datetime:
    return datetime.now(TZ)


class _Track:
    def __init__(self, tid: int, cx: float, cy: float):
        self.tid = tid
        self.cx = cx
        self.cy = cy
        self.hits = 1
        self.misses = 0
        self.student_id = None
        self.student_votes: Dict[str, int] = {}
        self.scores: List[float] = []
        self.zone = None
        self.last_event_zone = None
        self.unknown_frames = 0


class AttendanceEngine:
    def __init__(self):
        self.processor = FaceProcessor()
        self.db = DatabaseManager()
        self.running = False
        self.embeddings: Dict[str, list] = {}
        self.names: Dict[str, tuple] = {}
        self.last_event_at: Dict[str, float] = {}
        self.tracks: Dict[int, _Track] = {}
        self.next_tid = 1
        self.unknown_count = 0
        self.recent_events: List[dict] = []
        self._write_q: queue.Queue = queue.Queue(maxsize=50)
        self._writer: Optional[threading.Thread] = None
        self._thread: Optional[threading.Thread] = None

    def load_embeddings(self) -> bool:
        if not self.db.connect():
            print("Database connection failed:", self.db.status)
            return False
        self.db.create_attendance_tables()
        self.embeddings = self.db.load_all_embeddings()
        self.names.clear()
        for sid in self.embeddings:
            brief = self.db.get_student_brief(sid)
            if brief:
                self.names[sid] = (brief[1], brief[2], brief[3] or "")
        print(f"Loaded embeddings for {len(self.embeddings)} students")
        return True

    def find_best_match(self, query_vec: np.ndarray):
        best_id = None
        best_score = -1.0
        qn = np.linalg.norm(query_vec) + 1e-8
        for student_id, vectors in self.embeddings.items():
            for stored in vectors:
                score = float(np.dot(query_vec, stored) / (qn * (np.linalg.norm(stored) + 1e-8)))
                if score > best_score:
                    best_score = score
                    best_id = student_id
        return best_id, best_score

    def _zone_for(self, cx: float, width: int) -> str:
        line_x = config.DOOR_LINE_X_RATIO * width
        on_right = cx >= line_x
        inside = on_right if config.INSIDE_IS_RIGHT else not on_right
        return "INSIDE" if inside else "OUTSIDE"

    def _match_track(self, cx: float, cy: float) -> _Track:
        best = None
        best_d = config.TRACK_MATCH_PX
        for tr in self.tracks.values():
            d = ((tr.cx - cx) ** 2 + (tr.cy - cy) ** 2) ** 0.5
            if d < best_d:
                best_d = d
                best = tr
        if best is None:
            best = _Track(self.next_tid, cx, cy)
            self.tracks[self.next_tid] = best
            self.next_tid += 1
        else:
            best.cx = 0.6 * best.cx + 0.4 * cx
            best.cy = 0.6 * best.cy + 0.4 * cy
            best.hits += 1
            best.misses = 0
        return best

    def _event_type_for_cross(self, student_id: str, new_zone: str) -> str:
        if new_zone == "INSIDE":
            last = self.last_event_at.get(student_id + ":type")
            if last == "EXIT":
                return "RE-ENTRY"
            return "ENTRY"
        return "EXIT"

    def _can_emit(self, student_id: str) -> bool:
        last = self.last_event_at.get(student_id, 0.0)
        return (time.time() - last) >= config.EVENT_COOLDOWN_SECONDS

    def _emit(self, student_id: str, event_type: str, confidence: float, status: str) -> Optional[dict]:
        if not self._can_emit(student_id):
            return None
        when = now_kolkata()
        self.last_event_at[student_id] = time.time()
        self.last_event_at[student_id + ":type"] = event_type
        name, class_name, roll = self.names.get(student_id, (student_id, "", ""))
        event = {
            "student_id": student_id,
            "name": name,
            "class_name": class_name,
            "roll": roll,
            "event_type": event_type,
            "when": when,
            "confidence": confidence,
            "status": status,
            "saved": False,
        }
        self.recent_events.append(event)
        self.recent_events = self.recent_events[-30:]
        try:
            self._write_q.put_nowait((student_id, event_type, when, confidence, status, event, class_name))
        except queue.Full:
            print("Attendance write queue full; event kept on screen only")
        return event

    def _writer_loop(self):
        writer = DatabaseManager()
        if not writer.connect():
            print("Attendance writer could not connect:", writer.status)
            return
        while self.running or not self._write_q.empty():
            try:
                item = self._write_q.get(timeout=0.3)
            except queue.Empty:
                continue
            student_id, event_type, when, confidence, status, event, class_name = item
            try:
                lecture_id, lecture_title = None, ""
                try:
                    lec = writer.get_lecture_at(class_name, when) if class_name else None
                    if lec:
                        lecture_id, lecture_title = int(lec[0]), str(lec[1])
                except Exception as e:
                    print(f"Lecture lookup failed: {e}")
                eid = writer.save_attendance_event(
                    student_id, event_type, when, config.ATTENDANCE_CAMERA_ID,
                    confidence, status, lecture_id=lecture_id,
                )
                event["lecture"] = lecture_title
                event["saved"] = eid is not None
                event["event_id"] = eid
                print(f"[{event_type}] {student_id} {when.strftime('%H:%M:%S')} id={eid} {status}"
                      + (f" lecture={lecture_title}" if lecture_title else ""))
            except Exception as e:
                print(f"Save event failed: {e}")
        writer.disconnect()

    def process_frame(self, frame):
        overlays = []
        if frame is None:
            return overlays
        height, width = frame.shape[:2]
        faces = self.processor.detect_faces(frame)
        seen = set()
        if faces is not None:
            for face in faces:
                x, y, w, h = face[:4].astype(int)
                good, reason = self.processor.check_quality(frame, face, allow_turn=True)
                cx, cy = x + w / 2.0, y + h / 2.0
                tr = self._match_track(cx, cy)
                seen.add(tr.tid)
                label = reason if not good else "Face"
                color = (0, 165, 255)
                score = 0.0
                if good:
                    vec = self.processor.extract_feature(frame, face)
                    if vec is not None:
                        student_id, score = self.find_best_match(vec)
                        if student_id is not None and score >= config.RECOGNITION_THRESHOLD:
                            tr.student_votes[student_id] = tr.student_votes.get(student_id, 0) + 1
                            tr.scores.append(score)
                            tr.student_id = max(tr.student_votes, key=tr.student_votes.get)
                            name = self.names.get(tr.student_id, (tr.student_id, "", ""))[0]
                            label = f"{name} {score:.2f}"
                            color = (0, 200, 0)
                        elif student_id is not None and score >= config.REVIEW_THRESHOLD:
                            label = f"Uncertain {score:.2f}"
                            color = (0, 215, 255)
                        else:
                            label = "Unknown"
                            color = (0, 0, 220)
                            self.unknown_count += 1
                    zone = self._zone_for(tr.cx, width)
                    stable_id = tr.student_id
                    votes = tr.student_votes.get(stable_id, 0) if stable_id else 0
                    if (
                        tr.zone is not None
                        and zone != tr.zone
                        and tr.hits >= config.TRACK_MIN_HITS
                        and stable_id
                        and votes >= 3
                    ):
                        event_type = self._event_type_for_cross(stable_id, zone)
                        mean_score = float(np.mean(tr.scores[-5:])) if tr.scores else score
                        status = "CONFIRMED" if mean_score >= config.RECOGNITION_THRESHOLD else "PENDING"
                        if tr.last_event_zone != zone:
                            self._emit(stable_id, event_type, mean_score, status)
                            tr.last_event_zone = zone
                    tr.zone = zone
                    label = f"{label} | {zone}"
                overlays.append({
                    "box": (x, y, w, h),
                    "label": label,
                    "color": color,
                    "track_id": tr.tid,
                })
        for tid, tr in list(self.tracks.items()):
            if tid not in seen:
                tr.misses += 1
                if tr.misses > config.TRACK_MAX_MISSES:
                    del self.tracks[tid]
        return overlays

    def _loop(self):
        print("Wall attendance loop started")
        while self.running:
            frame = camera_manager.get_attendance_frame()
            self.process_frame(frame)
            time.sleep(0.04)
        print("Wall attendance loop stopped")

    def start(self, open_camera: bool = True) -> bool:
        if self.running:
            return True
        if not self.embeddings and not self.load_embeddings():
            return False
        if open_camera and not camera_manager.start_for_attendance():
            print("Failed to start wall camera")
            return False
        self.running = True
        self._writer = threading.Thread(target=self._writer_loop, daemon=True)
        self._writer.start()
        if open_camera:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        return True

    def stop(self):
        self.running = False
        if self._thread:
            self._thread.join(timeout=2)
        if self._writer:
            self._writer.join(timeout=3)
        camera_manager.stop_attendance()
        self.db.disconnect()


if __name__ == "__main__":
    engine = AttendanceEngine()
    if not engine.start(open_camera=True):
        raise SystemExit(1)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping...")
        engine.stop()