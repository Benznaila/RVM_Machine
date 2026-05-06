# =============================================================================
# sensors/ultrasonic.py — Capteurs Ultrason HC-SR04 (Niveau des Bacs)
# =============================================================================
import time
import logging
import RPi.GPIO as GPIO
from config import (
    ULTRASONIC_PET_TRIG, ULTRASONIC_PET_ECHO,
    ULTRASONIC_ALU_TRIG, ULTRASONIC_ALU_ECHO,
    BIN_HEIGHT_CM, OBJECT_DETECTION_THRESHOLD_CM
)

logger = logging.getLogger(__name__)
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)


class UltrasonicSensor:
    def __init__(self, trig_pin: int, echo_pin: int, bin_type: str):
        self.trig = trig_pin
        self.echo = echo_pin
        self.bin_type = bin_type
        self.bin_height = BIN_HEIGHT_CM[bin_type]

        GPIO.setup(self.trig, GPIO.OUT)
        GPIO.setup(self.echo, GPIO.IN)
        GPIO.output(self.trig, False)
        time.sleep(0.05)
        logger.info(f"Ultrason [{bin_type}] : Initialisé (TRIG={trig_pin}, ECHO={echo_pin})")

    def _measure_distance_cm(self) -> float:
        """Envoie une impulsion ultrason et mesure la distance en cm."""
        GPIO.output(self.trig, True)
        time.sleep(0.00001)
        GPIO.output(self.trig, False)

        timeout = time.time() + 0.04  # 40ms timeout max
        pulse_start = time.time()
        while GPIO.input(self.echo) == 0:
            pulse_start = time.time()
            if pulse_start > timeout:
                return -1.0

        pulse_end = time.time()
        timeout = time.time() + 0.04
        while GPIO.input(self.echo) == 1:
            pulse_end = time.time()
            if pulse_end > timeout:
                return -1.0

        duration = pulse_end - pulse_start
        distance = round(duration * 17150, 1)  # cm
        return distance

    def get_distance_cm(self, samples: int = 5) -> float:
        """
        Retourne la distance moyenne (cm) entre le capteur et le contenu du bac.
        Plusieurs mesures pour filtrer le bruit.
        """
        readings = []
        for _ in range(samples):
            d = self._measure_distance_cm()
            if d > 0:
                readings.append(d)
            time.sleep(0.06)

        if not readings:
            logger.warning(f"Ultrason [{self.bin_type}] : Aucune mesure valide.")
            return -1.0

        avg = round(sum(readings) / len(readings), 1)
        logger.debug(f"Ultrason [{self.bin_type}] : Distance = {avg} cm")
        return avg

    def get_fill_percentage(self) -> float:
        """
        Calcule le % de remplissage du bac.
        0% = vide, 100% = plein.
        distance_capteur_vs_fond = bin_height - distance_mesurée
        """
        dist = self.get_distance_cm()
        if dist < 0:
            return -1.0

        fill_cm = self.bin_height - dist
        fill_cm = max(0.0, min(fill_cm, self.bin_height))
        pct = round((fill_cm / self.bin_height) * 100, 1)
        logger.info(f"Ultrason [{self.bin_type}] : Remplissage = {pct}%")
        return pct

    def get_fill_kg(self, capacity_kg: float) -> float:
        """Convertit le % de remplissage en kg (basé sur la capacité du bac)."""
        pct = self.get_fill_percentage()
        if pct < 0:
            return -1.0
        return round((pct / 100.0) * capacity_kg, 2)

    def detect_object(self) -> bool:
        """Détecte si un objet est présent devant le capteur (zone d'insertion)."""
        dist = self.get_distance_cm(samples=3)
        detected = 0 < dist < OBJECT_DETECTION_THRESHOLD_CM
        if detected:
            logger.info(f"Ultrason [{self.bin_type}] : Objet détecté à {dist} cm")
        return detected

    def cleanup(self):
        GPIO.cleanup([self.trig, self.echo])


# ─── Instances globales (une par bac) ─────────────────────────────────────────
def create_sensors() -> dict:
    return {
        "PET": UltrasonicSensor(ULTRASONIC_PET_TRIG, ULTRASONIC_PET_ECHO, "PET"),
        "ALU": UltrasonicSensor(ULTRASONIC_ALU_TRIG, ULTRASONIC_ALU_ECHO, "ALU"),
    }
