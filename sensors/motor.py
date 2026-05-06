# =============================================================================
# sensors/motor.py — Moteur Pas à Pas 28BYJ-48 (via ULN2003)
# =============================================================================
# Contrôle l'aiguillage pour diriger l'objet vers le bon bac (PET ou ALU).
# Séquence en demi-pas (8 étapes) pour plus de précision et de douceur.
# =============================================================================
import time
import logging
import RPi.GPIO as GPIO
from config import MOTOR_PINS, MOTOR_STEP_DELAY, MOTOR_STEPS_PET, MOTOR_STEPS_ALU

logger = logging.getLogger(__name__)

# ─── Séquence demi-pas (8 étapes) ─────────────────────────────────────────────
HALF_STEP_SEQUENCE = [
    [1, 0, 0, 0],
    [1, 1, 0, 0],
    [0, 1, 0, 0],
    [0, 1, 1, 0],
    [0, 0, 1, 0],
    [0, 0, 1, 1],
    [0, 0, 0, 1],
    [1, 0, 0, 1],
]


class StepperMotor:
    def __init__(self):
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        for pin in MOTOR_PINS:
            GPIO.setup(pin, GPIO.OUT)
            GPIO.output(pin, 0)
        logger.info(f"Moteur : 28BYJ-48 initialisé sur GPIO {MOTOR_PINS}")

    def _step(self, step_index: int):
        """Applique un demi-pas selon l'index de la séquence."""
        sequence = HALF_STEP_SEQUENCE[step_index % 8]
        for pin_num, val in zip(MOTOR_PINS, sequence):
            GPIO.output(pin_num, val)
        time.sleep(MOTOR_STEP_DELAY)

    def rotate(self, steps: int):
        """
        Tourne le moteur du nombre de pas donné.
        steps > 0 : sens horaire (→ Bac PET)
        steps < 0 : sens anti-horaire (→ Bac ALU)
        """
        direction = 1 if steps > 0 else -1
        abs_steps = abs(steps)

        logger.info(f"Moteur : Rotation {'horaire' if direction > 0 else 'anti-horaire'} — {abs_steps} pas")

        step_index = 0
        for _ in range(abs_steps):
            self._step(step_index)
            step_index = (step_index + direction) % 8

        self._release()

    def route_to_pet(self):
        """Oriente l'aiguillage vers le bac PET."""
        logger.info("Moteur : Aiguillage → BAC PET")
        self.rotate(MOTOR_STEPS_PET)

    def route_to_alu(self):
        """Oriente l'aiguillage vers le bac ALU."""
        logger.info("Moteur : Aiguillage → BAC ALU")
        self.rotate(MOTOR_STEPS_ALU)

    def route_to(self, bin_type: str):
        """Dispatch selon le type détecté par YOLO."""
        if bin_type == "PET":
            self.route_to_pet()
        elif bin_type == "ALU":
            self.route_to_alu()
        else:
            logger.error(f"Moteur : Type inconnu '{bin_type}' — aucun mouvement.")

    def return_to_center(self):
        """Revient à la position neutre (centre)."""
        logger.info("Moteur : Retour position centrale")
        # Inverse du dernier mouvement (simplifié : on suppose un demi-tour retour)
        self.rotate(-MOTOR_STEPS_PET)

    def _release(self):
        """Coupe le courant dans les bobines pour éviter la surchauffe."""
        for pin in MOTOR_PINS:
            GPIO.output(pin, 0)

    def cleanup(self):
        self._release()
        GPIO.cleanup(MOTOR_PINS)
        logger.info("Moteur : GPIO libéré.")
