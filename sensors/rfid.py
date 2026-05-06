# =============================================================================
# sensors/rfid.py — Lecture et Écriture RFID (RC522)
# =============================================================================
# Gère la carte RFID du client.
# Format de données : "PTS:0001234" dans le bloc 4 de la carte MIFARE Classic.
# =============================================================================

import mfrc522
import time
import logging

logger = logging.getLogger(__name__)

# ─── Bloc de stockage sur la carte RFID ───────────────────────────────────────
RFID_DATA_BLOCK = 4       # Bloc 4 du secteur 1 (sector key A par défaut)
RFID_KEY        = [0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF]  # Clé usine MIFARE


class RFIDReader:
    def __init__(self):
        self.reader = mfrc522.MFRC522()
        logger.info("RFID : RC522 initialisé.")

    # ─── Attendre qu'une carte soit présentée (avec timeout) ──────────────────
    def wait_for_card(self, timeout_s: float = 30) -> list | None:
        """
        Attend qu'une carte soit détectée.
        Retourne l'UID de la carte ou None si timeout.
        """
        start = time.time()
        logger.info(f"RFID : En attente d'une carte ({timeout_s}s max)...")

        while time.time() - start < timeout_s:
            (status, tag_type) = self.reader.MFRC522_Request(self.reader.PICC_REQIDL)
            if status == self.reader.MI_OK:
                (status, uid) = self.reader.MFRC522_Anticoll()
                if status == self.reader.MI_OK:
                    logger.info(f"RFID : Carte détectée — UID: {uid}")
                    return uid
            time.sleep(0.1)

        logger.warning("RFID : Timeout — aucune carte détectée.")
        return None

    # ─── Authentification d'un bloc ───────────────────────────────────────────
    def _authenticate(self, uid: list, block: int) -> bool:
        self.reader.MFRC522_SelectTag(uid)
        status = self.reader.MFRC522_Auth(
            self.reader.PICC_AUTHENT1A,
            block,
            RFID_KEY,
            uid
        )
        return status == self.reader.MI_OK

    # ─── Lire les points depuis la carte ──────────────────────────────────────
    def read_points(self, uid: list) -> int:
        """
        Lit les points stockés sur la carte RFID.
        Retourne 0 si la carte est vierge ou illisible.
        """
        if not self._authenticate(uid, RFID_DATA_BLOCK):
            logger.error("RFID : Échec authentification pour lecture.")
            return 0

        data = self.reader.MFRC522_Read(RFID_DATA_BLOCK)
        self.reader.MFRC522_StopCrypto1()

        if data is None:
            logger.warning("RFID : Aucune donnée lue.")
            return 0

        try:
            text = bytes(data[:16]).decode('utf-8').strip('\x00').strip()
            if text.startswith("PTS:"):
                pts = int(text[4:])
                logger.info(f"RFID : Points lus = {pts}")
                return pts
        except (ValueError, UnicodeDecodeError):
            logger.warning("RFID : Carte vierge ou format non reconnu. Initialisation à 0.")

        return 0

    # ─── Écrire les points sur la carte ───────────────────────────────────────
    def write_points(self, uid: list, points: int) -> bool:
        """
        Écrit les points sur la carte RFID.
        Retourne True si succès, False sinon.
        """
        if points < 0:
            points = 0
        if points > 9999999:
            points = 9999999  # Max 7 chiffres

        if not self._authenticate(uid, RFID_DATA_BLOCK):
            logger.error("RFID : Échec authentification pour écriture.")
            return False

        # Format : "PTS:0001234\x00\x00\x00\x00\x00" (16 bytes)
        text = f"PTS:{points:07d}"
        data = [ord(c) for c in text] + [0] * (16 - len(text))

        self.reader.MFRC522_Write(RFID_DATA_BLOCK, data)
        self.reader.MFRC522_StopCrypto1()

        logger.info(f"RFID : Points écrits = {points}")
        return True

    # ─── Ajouter des points à la carte ────────────────────────────────────────
    def add_points(self, uid: list, points_to_add: int) -> int:
        """
        Lit les points actuels, ajoute points_to_add, et ré-écrit.
        Retourne le nouveau total de points.
        """
        current = self.read_points(uid)
        new_total = current + points_to_add
        success = self.write_points(uid, new_total)
        if not success:
            logger.error("RFID : Impossible d'écrire les nouveaux points.")
            return current
        return new_total

    def close(self):
        logger.info("RFID : Fermeture du lecteur.")
