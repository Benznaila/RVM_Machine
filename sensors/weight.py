# =============================================================================
# sensors/weight.py — Capteur de Poids (HX711 + Load Cell)
# =============================================================================
import time
import logging
import RPi.GPIO as GPIO
from hx711 import HX711
from config import WEIGHT_DT_PIN, WEIGHT_SCK_PIN, WEIGHT_REFERENCE_UNIT, TIMEOUT_WEIGHING

logger = logging.getLogger(__name__)


class WeightSensor:
    def __init__(self):
        self.hx = HX711(WEIGHT_DT_PIN, WEIGHT_SCK_PIN)
        self.hx.set_reading_format("MSB", "MSB")
        self.hx.set_reference_unit(WEIGHT_REFERENCE_UNIT)
        self.hx.reset()
        self.hx.tare()
        logger.info("Balance : HX711 initialisée et tarée.")

    def tare(self):
        """Remet la balance à zéro (tare)."""
        self.hx.tare()
        logger.info("Balance : Tare effectuée.")

    def read_weight_kg(self, samples: int = 10) -> float:
        """
        Lit le poids en kg (moyenne de plusieurs mesures).
        Retourne 0.0 si aucun objet ou lecture invalide.
        """
        try:
            val = self.hx.get_weight(samples)
            weight_kg = max(0.0, round(val / 1000.0, 3))  # grammes → kg
            logger.info(f"Balance : Poids mesuré = {weight_kg} kg")
            return weight_kg
        except Exception as e:
            logger.error(f"Balance : Erreur lecture — {e}")
            return 0.0

    def wait_stable_weight(self, min_weight_kg: float = 0.05) -> float:
        """
        Attend que la balance se stabilise (objet posé).
        Retourne le poids stabilisé ou 0.0 si timeout.
        """
        logger.info("Balance : Attente stabilisation du poids...")
        start = time.time()
        prev = 0.0

        while time.time() - start < TIMEOUT_WEIGHING:
            current = self.read_weight_kg()
            if current >= min_weight_kg and abs(current - prev) < 0.005:
                logger.info(f"Balance : Poids stable = {current} kg")
                return current
            prev = current
            time.sleep(0.3)

        logger.warning("Balance : Timeout — poids non stabilisé.")
        return 0.0

    def cleanup(self):
        GPIO.cleanup()
