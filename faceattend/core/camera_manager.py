import cv2
import threading
import time
from typing import Optional, Dict, List
import numpy as np
from faceattend.core import config


def _open_capture(index: int):
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(index)
    return cap


class CameraManager:
    def __init__(self):
        self.cameras: Dict[int, dict] = {}
        self.registration_camera_index = config.REGISTRATION_CAMERA_INDEX
        self.attendance_camera_index = config.ATTENDANCE_CAMERA_INDEX
        self.entry_camera_index = config.ATTENDANCE_CAMERA_INDEX
        self.exit_camera_index = config.ATTENDANCE_CAMERA_INDEX

    def list_available_cameras(self, max_index: int = 8) -> List[int]:
        available = []
        for i in range(max_index):
            if i in self.cameras and self.cameras[i]["running"]:
                available.append(i)
                continue
            cap = _open_capture(i)
            if cap.isOpened():
                ret, _ = cap.read()
                if ret:
                    available.append(i)
                cap.release()
        return available

    def _capture_loop(self, index: int):
        while index in self.cameras and self.cameras[index]["running"]:
            cap = self.cameras[index]["cap"]
            if cap is None or not cap.isOpened():
                time.sleep(0.05)
                continue
            ret, frame = cap.read()
            if ret:
                with self.cameras[index]["lock"]:
                    self.cameras[index]["frame"] = frame
                    self.cameras[index]["last_ok"] = time.time()
            else:
                time.sleep(0.02)

    def start_camera(self, index: int) -> bool:
        if index in self.cameras and self.cameras[index]["running"]:
            return True
        cap = _open_capture(index)
        if not cap.isOpened():
            print(f"Failed to open camera {index}")
            return False
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
        cap.set(cv2.CAP_PROP_FPS, config.TARGET_FPS)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.cameras[index] = {
            "cap": cap,
            "frame": None,
            "lock": threading.Lock(),
            "running": True,
            "thread": None,
            "last_ok": 0.0,
        }
        t = threading.Thread(target=self._capture_loop, args=(index,), daemon=True)
        self.cameras[index]["thread"] = t
        t.start()
        print(f"Camera {index} started")
        return True

    def stop_camera(self, index: int):
        if index not in self.cameras:
            return
        self.cameras[index]["running"] = False
        thread = self.cameras[index]["thread"]
        if thread:
            thread.join(timeout=1.5)
        cap = self.cameras[index]["cap"]
        if cap:
            cap.release()
        del self.cameras[index]
        print(f"Camera {index} stopped")

    def get_frame(self, index: int) -> Optional[np.ndarray]:
        if index not in self.cameras:
            return None
        with self.cameras[index]["lock"]:
            frame = self.cameras[index]["frame"]
            return None if frame is None else frame.copy()

    def camera_status(self, index: int) -> str:
        if index not in self.cameras or not self.cameras[index]["running"]:
            return "DISCONNECTED"
        last = self.cameras[index]["last_ok"]
        if last and (time.time() - last) > 2.0:
            return "NO FRAMES"
        if self.cameras[index]["frame"] is None:
            return "WAITING"
        return "CONNECTED"

    def reconnect(self, index: int) -> bool:
        self.stop_camera(index)
        return self.start_camera(index)

    def start_for_registration(self, preferred_index: Optional[int] = None) -> bool:
        index = config.REGISTRATION_CAMERA_INDEX if preferred_index is None else preferred_index
        self.registration_camera_index = index
        if index == self.attendance_camera_index and self.camera_status(index) == "CONNECTED":
            print("Registration index is already used by the wall camera. Pick another REG_CAMERA_INDEX.")
            return False
        return self.start_camera(index)

    def start_for_attendance(self, preferred_index: Optional[int] = None) -> bool:
        index = config.ATTENDANCE_CAMERA_INDEX if preferred_index is None else preferred_index
        self.attendance_camera_index = index
        self.entry_camera_index = index
        self.exit_camera_index = index
        if index == self.registration_camera_index and index in self.cameras:
            print("Wall camera index is already used for registration. Stop registration or change ATT_CAMERA_INDEX.")
            return False
        return self.start_camera(index)

    def start_for_live_attendance(self):
        return self.start_for_attendance()

    def get_registration_frame(self):
        return self.get_frame(self.registration_camera_index)

    def get_attendance_frame(self):
        return self.get_frame(self.attendance_camera_index)

    def get_entry_frame(self):
        return self.get_attendance_frame()

    def get_exit_frame(self):
        return None

    def stop_registration(self):
        if self.registration_camera_index != self.attendance_camera_index:
            self.stop_camera(self.registration_camera_index)

    def stop_attendance(self):
        if self.attendance_camera_index != self.registration_camera_index:
            self.stop_camera(self.attendance_camera_index)

    def stop_all(self):
        for idx in list(self.cameras.keys()):
            self.stop_camera(idx)


camera_manager = CameraManager()