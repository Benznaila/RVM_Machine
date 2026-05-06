# =============================================================================
# main.py — Machine à États Principale de la RVM
# =============================================================================
#
#  ÉTATS :
#  IDLE → SCAN_RFID → WAIT_OBJECT → DETECT → WEIGH → SORT → REWARD → SYNC → IDLE
#
#  Lancement : python main.py
# =============================================================================

import time
import signal
import logging
import threading
import sys
import json

import RPi.GPIO as GPIO
from websocket_server import WebsocketServer

from config import (
    MACHINE_ID, TIMEOUT_SCAN, TIMEOUT_INSERT,
    TIMEOUT_DETECTION, POINTS_PER_KG, WS_PORT
)
from sensors.rfid      import RFIDReader
from sensors.weight    import WeightSensor
from sensors.ultrasonic import create_sensors
from sensors.motor     import StepperMotor
from vision.camera     import Camera
from vision.classifier import ObjectClassifier
from api               import backend

# =============================================================================
# LOGGING
# =============================================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s : %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("rvm.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("main")

# =============================================================================
# ÉTATS DE LA MACHINE
# =============================================================================
class State:
    IDLE        = "IDLE"
    SCAN_RFID   = "SCAN_RFID"
    WAIT_OBJECT = "WAIT_OBJECT"
    DETECT      = "DETECT"
    WEIGH       = "WEIGH"
    SORT        = "SORT"
    REWARD      = "REWARD"
    SYNC        = "SYNC"
    ERROR       = "ERROR"


# =============================================================================
# MACHINE RVM
# =============================================================================
class RVM:
    def __init__(self):
        logger.info("=" * 60)
        logger.info(f"  RVM {MACHINE_ID} — Démarrage")
        logger.info("=" * 60)

        # ─── Initialisation des composants ────────────────────────────────────
        self.rfid       = RFIDReader()
        self.weight     = WeightSensor()
        self.ultrasonic = create_sensors()        # {"PET": ..., "ALU": ...}
        self.motor      = StepperMotor()
        self.camera     = Camera(use_libcamera=True)  # <-- Activation de la Pi Camera
        self.yolo       = ObjectClassifier()

        # ─── Récupère les infos de la machine depuis le backend ───────────────
        self.machine_info  = None
        self.machine_mongo_id = None
        self.bin_ids       = {}   # {"PET": "mongo_id_bac_pet", "ALU": "..."}
        self._load_machine_info()

        # ─── État courant ─────────────────────────────────────────────────────
        self.state      = State.IDLE
        self.client_uid = None
        self.obj_type   = None
        self.obj_weight = 0.0
        self.points_earned = 0

        # ─── Thread heartbeat (ping backend toutes les 5 min) ─────────────────
        self._running = True
        self._hb_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._hb_thread.start()

        # ─── Serveur WebSocket (UI Flutter) ───────────────────────────────────
        self.ws_server = WebsocketServer(host='0.0.0.0', port=WS_PORT, loglevel=logging.WARNING)
        self.ws_thread = threading.Thread(target=self.ws_server.run_forever, daemon=True)
        self.ws_thread.start()
        logger.info(f"WebSocket : Serveur démarré sur le port {WS_PORT}")

        # ─── Gestion signal CTRL+C ────────────────────────────────────────────
        signal.signal(signal.SIGINT,  self._shutdown)
        signal.signal(signal.SIGTERM, self._shutdown)

    # ─── Récupération des IDs MongoDB ─────────────────────────────────────────
    def _load_machine_info(self):
        info = backend.get_machine_info(MACHINE_ID)
        if not info:
            logger.warning("Machine info non disponible (mode hors-ligne).")
            return
        self.machine_info     = info
        self.machine_mongo_id = info.get("_id")
        bins = info.get("recyclingBins", [])
        for b in bins:
            self.bin_ids[b["type"]] = b["_id"]
        logger.info(f"Machine chargée : _id={self.machine_mongo_id}, bacs={self.bin_ids}")

    # ─── Heartbeat périodique ─────────────────────────────────────────────────
    def _heartbeat_loop(self):
        while self._running:
            try:
                backend.heartbeat()
            except Exception as e:
                logger.error(f"Heartbeat : {e}")
            time.sleep(300)  # toutes les 5 minutes

    # ─── Diffusion au Frontend Flutter ────────────────────────────────────────
    def _broadcast_ui(self, state_name: str, extra_data: dict = None):
        """Envoie l'état courant et les données à l'application Flutter via WebSocket."""
        payload = {"state": state_name}
        if extra_data:
            payload.update(extra_data)
        
        try:
            message = json.dumps(payload)
            self.ws_server.send_message_to_all(message)
            logger.debug(f"WS Broadcast -> {message}")
        except Exception as e:
            logger.error(f"Erreur WebSocket Broadcast : {e}")

    # =========================================================================
    # BOUCLE PRINCIPALE
    # =========================================================================
    def run(self):
        logger.info("RVM : Boucle principale démarrée.")
        while self._running:
            try:
                if   self.state == State.IDLE:        self._state_idle()
                elif self.state == State.SCAN_RFID:   self._state_scan_rfid()
                elif self.state == State.WAIT_OBJECT: self._state_wait_object()
                elif self.state == State.DETECT:      self._state_detect()
                elif self.state == State.WEIGH:       self._state_weigh()
                elif self.state == State.SORT:        self._state_sort()
                elif self.state == State.REWARD:      self._state_reward()
                elif self.state == State.SYNC:        self._state_sync()
                elif self.state == State.ERROR:       self._state_error()
            except Exception as e:
                logger.exception(f"Erreur non gérée dans l'état {self.state} : {e}")
                self.state = State.ERROR

    # =========================================================================
    # ÉTATS
    # =========================================================================

    def _state_idle(self):
        """Machine en attente. Affiche le message d'accueil."""
        logger.info("─── ÉTAT : IDLE ───")
        self._broadcast_ui(State.IDLE)
        self._reset_session()
        self.state = State.SCAN_RFID

    # ─────────────────────────────────────────────────────────────────────────
    def _state_scan_rfid(self):
        """Attend le scan de la carte RFID client."""
        logger.info("─── ÉTAT : SCAN_RFID ───")
        self._broadcast_ui(State.SCAN_RFID)
        
        uid = self.rfid.wait_for_card(timeout_s=TIMEOUT_SCAN)

        if uid is None:
            logger.info("Scan RFID : Timeout — retour IDLE.")
            self._broadcast_ui("TIMEOUT")
            time.sleep(2)
            self.state = State.IDLE
            return

        self.client_uid    = uid
        current_points     = self.rfid.read_points(uid)
        logger.info(f"Client UID={uid} — Points actuels : {current_points}")
        
        # Succès : On informe Flutter
        self._broadcast_ui("RFID_SUCCESS", {"points": current_points})
        time.sleep(2)
        
        self.state = State.WAIT_OBJECT

    # ─────────────────────────────────────────────────────────────────────────
    def _state_wait_object(self):
        """Attend que le client insère un objet (capteur ultrason bac entrée)."""
        logger.info("─── ÉTAT : WAIT_OBJECT ───")
        self._broadcast_ui(State.WAIT_OBJECT)
        
        start = time.time()
        # On utilise le capteur PET comme capteur d'entrée (zone d'insertion)
        sensor = self.ultrasonic["PET"]

        while time.time() - start < TIMEOUT_INSERT:
            if sensor.detect_object():
                logger.info("Objet détecté dans la zone d'insertion.")
                time.sleep(0.5)  # Laisser l'objet se stabiliser
                self.state = State.DETECT
                return
            time.sleep(0.2)

        logger.info("Timeout insertion — retour IDLE.")
        self._broadcast_ui("TIMEOUT")
        time.sleep(2)
        self.state = State.IDLE

    # ─────────────────────────────────────────────────────────────────────────
    def _state_detect(self):
        """Capture une image et classifie l'objet avec YOLO."""
        logger.info("─── ÉTAT : DETECT ───")
        self._broadcast_ui(State.DETECT)

        try:
            img_path  = self.camera.capture()
            label, conf = self.yolo.classify(img_path)
        except Exception as e:
            logger.error(f"YOLO : Erreur — {e}")
            self._broadcast_ui("ERROR_CAMERA")
            time.sleep(2)
            self.state = State.IDLE
            return

        if label is None:
            logger.warning("YOLO : Objet non classifiable. Retour IDLE.")
            self._broadcast_ui("DETECT_FAIL")
            time.sleep(2)
            self.state = State.IDLE
            return

        self.obj_type = label
        logger.info(f"YOLO : {label} détecté ({conf:.0%})")
        self._broadcast_ui("DETECT_SUCCESS", {"type": label, "confidence": round(conf, 2)})
        time.sleep(1)
        self.state = State.WEIGH

    # ─────────────────────────────────────────────────────────────────────────
    def _state_weigh(self):
        """Pèse l'objet et calcule les points à attribuer."""
        logger.info("─── ÉTAT : WEIGH ───")
        self._broadcast_ui(State.WEIGH)

        self.weight.tare()  # Remet à zéro avant pesée
        w = self.weight.wait_stable_weight(min_weight_kg=0.01)

        if w <= 0:
            self._broadcast_ui("WEIGH_FAIL")
            time.sleep(2)
            self.state = State.IDLE
            return

        self.obj_weight    = w
        pts_per_kg         = POINTS_PER_KG.get(self.obj_type, 10)
        self.points_earned = int(w * pts_per_kg)

        logger.info(f"Pesée : {w} kg → +{self.points_earned} pts")
        self._broadcast_ui("WEIGH_SUCCESS", {"weight_kg": w, "points_earned": self.points_earned})
        time.sleep(1)
        self.state = State.SORT

    # ─────────────────────────────────────────────────────────────────────────
    def _state_sort(self):
        """Oriente le moteur pas à pas vers le bon bac."""
        logger.info("─── ÉTAT : SORT ───")
        self._broadcast_ui(State.SORT, {"type": self.obj_type})

        self.motor.route_to(self.obj_type)
        time.sleep(1)
        self.motor.return_to_center()

        logger.info(f"Tri : Objet envoyé vers bac {self.obj_type}")
        self.state = State.REWARD

    # ─────────────────────────────────────────────────────────────────────────
    def _state_reward(self):
        """Écrit les points sur la carte RFID du client."""
        logger.info("─── ÉTAT : REWARD ───")
        self._broadcast_ui(State.REWARD, {"points_to_add": self.points_earned})

        uid = self.rfid.wait_for_card(timeout_s=10)
        if uid is None:
            logger.warning("RFID écriture : carte non présentée.")
            self._broadcast_ui("REWARD_FAIL")
            time.sleep(2)
            self.state = State.SYNC
            return

        new_total = self.rfid.add_points(uid, self.points_earned)
        logger.info(f"RFID : +{self.points_earned} pts — Total : {new_total}")
        self._broadcast_ui("REWARD_SUCCESS", {"total_points": new_total})
        time.sleep(3)
        self.state = State.SYNC

    # ─────────────────────────────────────────────────────────────────────────
    def _state_sync(self):
        """Synchronise les données avec le backend."""
        logger.info("─── ÉTAT : SYNC ───")
        self._broadcast_ui(State.SYNC)

        # 1. Logger le produit recyclé (déclenche aussi la MAJ du bac backend)
        if self.machine_mongo_id:
            backend.log_recycled_product(
                self.machine_mongo_id,
                self.obj_type,
                self.obj_weight
            )

        # 2. MAJ du niveau bac via ultrason (lecture physique réelle)
        if self.obj_type in self.bin_ids and self.obj_type in self.ultrasonic:
            # Capacité du bac depuis les infos machine
            capacity_kg = 50.0  # défaut petit; sera affiné si info dispo
            if self.machine_info:
                bins = self.machine_info.get("recyclingBins", [])
                for b in bins:
                    if b["type"] == self.obj_type:
                        capacity_kg = b.get("capacity_kg", 50)

            fill_kg = self.ultrasonic[self.obj_type].get_fill_kg(capacity_kg)
            if fill_kg >= 0:
                backend.update_bin_level(self.bin_ids[self.obj_type], fill_kg)

        logger.info("SYNC : Terminé.")
        self._broadcast_ui("DONE")
        time.sleep(2)
        self.state = State.IDLE

    # ─────────────────────────────────────────────────────────────────────────
    def _state_error(self):
        """État d'erreur — attend 5s puis retourne en IDLE."""
        logger.error("─── ÉTAT : ERROR ── Redémarrage dans 5s...")
        self._broadcast_ui(State.ERROR)
        time.sleep(5)
        self.state = State.IDLE

    # =========================================================================
    # UTILITAIRES
    # =========================================================================

    def _reset_session(self):
        """Remet à zéro les variables de session client."""
        self.client_uid    = None
        self.obj_type      = None
        self.obj_weight    = 0.0
        self.points_earned = 0

    # ─── Arrêt propre ─────────────────────────────────────────────────────────
    def _shutdown(self, *args):
        logger.info("RVM : Arrêt en cours...")
        self._running = False
        self.camera.release()
        self.motor.cleanup()
        self.weight.cleanup()
        GPIO.cleanup()
        
        if hasattr(self, 'ws_server'):
            self.ws_server.server_close()
            
        backend.set_machine_status(MACHINE_ID, "inactif")
        logger.info("RVM : Arrêt propre effectué.")
        sys.exit(0)


# =============================================================================
# POINT D'ENTRÉE
# =============================================================================
if __name__ == "__main__":
    rvm = RVM()
    rvm.run()
