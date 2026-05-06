# =============================================================================
# vision/camera.py — Capture d'Image pour YOLO
# =============================================================================
import cv2
import time
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

CAPTURE_PATH = "/tmp/rvm_capture.jpg"


class Camera:
    def __init__(self, use_libcamera: bool = True):
        """
        use_libcamera=True : Utilise 'libcamera-jpeg' (Pour la caméra officielle Raspberry Pi sur les OS récents).
        use_libcamera=False : Utilise cv2.VideoCapture(0) (Pour les webcams USB classiques).
        """
        self.use_libcamera = use_libcamera
        
        if not self.use_libcamera:
            self.cap = cv2.VideoCapture(0)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

            if not self.cap.isOpened():
                raise RuntimeError("Caméra : Impossible d'ouvrir le flux vidéo USB.")
            logger.info("Caméra : Initialisée via OpenCV (Webcam USB, 640x480)")
        else:
            logger.info("Caméra : Initialisée via libcamera (Caméra officielle Raspberry Pi)")

    def warmup(self, frames: int = 10):
        """Chauffe la caméra (pour OpenCV). Pour libcamera, c'est géré par le timeout (-t)."""
        if not self.use_libcamera:
            for _ in range(frames):
                self.cap.read()
            time.sleep(0.3)

    def capture(self, path: str = CAPTURE_PATH) -> str:
        """
        Capture une image et la sauvegarde.
        Retourne le chemin du fichier image.
        """
        Path(path).parent.mkdir(parents=True, exist_ok=True)

        if self.use_libcamera:
            # -t 500 : 500ms de warmup pour que la caméra ajuste sa lumière (auto-exposure)
            # -n : pas d'aperçu à l'écran (no preview)
            cmd = [
                "libcamera-jpeg", "-o", path, 
                "-t", "500", "--width", "640", "--height", "480", "-n"
            ]
            try:
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                logger.info(f"Caméra : Image capturée (libcamera) → {path}")
            except subprocess.CalledProcessError as e:
                raise RuntimeError(f"Caméra : Échec capture Pi Camera. La nappe est-elle bien branchée ? ({e})")
        else:
            self.warmup(5)
            ret, frame = self.cap.read()
            if not ret or frame is None:
                raise RuntimeError("Caméra : Échec de la capture OpenCV.")
            cv2.imwrite(path, frame)
            logger.info(f"Caméra : Image capturée (OpenCV) → {path}")

        return path

    def release(self):
        if not self.use_libcamera:
            self.cap.release()
        logger.info("Caméra : Flux libéré.")
