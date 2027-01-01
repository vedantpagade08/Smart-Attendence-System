"""Downloads the OpenCV Zoo face models into models/ and verifies them."""
import hashlib
import urllib.request
from pathlib import Path

BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
MODELS = {
    "face_detection_yunet/face_detection_yunet_2023mar.onnx":
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    "face_recognition_sface/face_recognition_sface_2021dec.onnx":
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
}

folder = Path(__file__).resolve().parents[1] / "models"
folder.mkdir(exist_ok=True)
for path, expected in MODELS.items():
    target = folder / path.split("/")[1]
    if not target.exists():
        print("Downloading", target.name)
        urllib.request.urlretrieve(BASE + path, target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
        target.unlink()
        raise SystemExit(f"Checksum mismatch: {target.name}. Please run again.")
print("Models ready.")
