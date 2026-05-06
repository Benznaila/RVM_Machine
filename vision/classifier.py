# =============================================================================
# vision/classifier.py — Classification YOLO (PET vs ALU)
# =============================================================================
# Utilise YOLOv8 nano pour classifier l'objet inséré.
# Le modèle doit être entraîné avec les classes ['PET', 'ALU'].
# =============================================================================
import logging
from ultralytics import YOLO
from config import YOLO_MODEL_PATH, YOLO_CONFIDENCE_THRESHOLD

logger = logging.getLogger(__name__)


class ObjectClassifier:
    def __init__(self):
        logger.info(f"YOLO : Chargement du modèle → {YOLO_MODEL_PATH}")
        self.model = YOLO(YOLO_MODEL_PATH)
        self.labels = self.model.names   # {0: 'ALU', 1: 'PET'} selon entraînement
        logger.info(f"YOLO : Modèle chargé — Classes : {self.labels}")

    def classify(self, image_path: str) -> tuple[str | None, float]:
        """
        Classifie l'image et retourne (label, confidence).
        Retourne (None, 0.0) si confiance insuffisante ou erreur.

        Utilise le mode classification (yolov8n-cls.pt).
        Si tu utilises un modèle de détection, adapte la section résultats.
        """
        try:
            results = self.model(image_path, verbose=False)
            result = results[0]

            # ─── Cas 1 : Modèle de Classification (yolov8n-cls) ──────────────
            if hasattr(result, 'probs') and result.probs is not None:
                top_idx = result.probs.top1
                confidence = float(result.probs.top1conf)
                label = self.labels[top_idx]

            # ─── Cas 2 : Modèle de Détection (yolov8n) ───────────────────────
            elif hasattr(result, 'boxes') and result.boxes is not None and len(result.boxes):
                best_box = max(result.boxes, key=lambda b: float(b.conf))
                confidence = float(best_box.conf)
                label = self.labels[int(best_box.cls)]
            else:
                logger.warning("YOLO : Aucune détection.")
                return None, 0.0

            if confidence < YOLO_CONFIDENCE_THRESHOLD:
                logger.warning(
                    f"YOLO : Confiance trop faible ({confidence:.0%}) pour '{label}'"
                )
                return None, confidence

            logger.info(f"YOLO : Résultat = {label} ({confidence:.0%})")
            return label, confidence

        except Exception as e:
            logger.error(f"YOLO : Erreur d'inférence — {e}")
            return None, 0.0
