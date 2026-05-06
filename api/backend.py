# =============================================================================
# api/backend.py — Communication avec le Backend RVM (API REST)
# =============================================================================
# Toutes les requêtes HTTP vers Node.js/Express.
# Gestion automatique des erreurs réseau + file d'attente offline (SQLite).
# =============================================================================
import requests
import sqlite3
import json
import time
import logging
from config import API_BASE_URL, API_TIMEOUT, API_RETRY_COUNT, OFFLINE_DB_PATH, MACHINE_ID

logger = logging.getLogger(__name__)

# ─── Session HTTP réutilisable ─────────────────────────────────────────────────
session = requests.Session()
session.headers.update({"Content-Type": "application/json"})


# =============================================================================
# FILE D'ATTENTE OFFLINE (SQLite local)
# =============================================================================
def _init_offline_db():
    conn = sqlite3.connect(OFFLINE_DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pending_requests (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            method  TEXT NOT NULL,
            url     TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at REAL DEFAULT (strftime('%s','now'))
        )
    """)
    conn.commit()
    conn.close()

_init_offline_db()


def _queue_offline(method: str, url: str, payload: dict):
    """Sauvegarde une requête échouée pour la rejouer plus tard."""
    conn = sqlite3.connect(OFFLINE_DB_PATH)
    conn.execute(
        "INSERT INTO pending_requests (method, url, payload) VALUES (?, ?, ?)",
        (method, url, json.dumps(payload))
    )
    conn.commit()
    conn.close()
    logger.warning(f"API : Requête mise en file offline → {method} {url}")


def flush_offline_queue():
    """Rejoue toutes les requêtes en attente si le réseau est disponible."""
    conn = sqlite3.connect(OFFLINE_DB_PATH)
    rows = conn.execute("SELECT id, method, url, payload FROM pending_requests ORDER BY id").fetchall()
    conn.close()

    if not rows:
        return

    logger.info(f"API : Flush offline — {len(rows)} requête(s) en attente")
    for row_id, method, url, payload_str in rows:
        payload = json.loads(payload_str)
        success = _request(method, url, payload, offline_fallback=False)
        if success:
            conn = sqlite3.connect(OFFLINE_DB_PATH)
            conn.execute("DELETE FROM pending_requests WHERE id = ?", (row_id,))
            conn.commit()
            conn.close()
            logger.info(f"API : Requête offline #{row_id} rejouée avec succès.")
        else:
            logger.warning(f"API : Requête offline #{row_id} toujours en échec.")
            break  # Ne pas continuer si le réseau est encore down


# =============================================================================
# REQUÊTE HTTP GÉNÉRIQUE
# =============================================================================
def _request(method: str, endpoint: str, payload: dict = None,
             offline_fallback: bool = True) -> dict | None:
    url = f"{API_BASE_URL}{endpoint}"
    for attempt in range(1, API_RETRY_COUNT + 1):
        try:
            resp = session.request(
                method, url,
                json=payload,
                timeout=API_TIMEOUT
            )
            resp.raise_for_status()
            logger.debug(f"API [{resp.status_code}] {method} {endpoint}")
            return resp.json() if resp.content else {}

        except requests.exceptions.ConnectionError:
            logger.warning(f"API : Tentative {attempt}/{API_RETRY_COUNT} — Hors ligne")
            time.sleep(1)
        except requests.exceptions.Timeout:
            logger.warning(f"API : Tentative {attempt}/{API_RETRY_COUNT} — Timeout")
            time.sleep(1)
        except requests.exceptions.HTTPError as e:
            logger.error(f"API : Erreur HTTP {e.response.status_code} — {e.response.text}")
            return None  # Pas de retry sur erreur HTTP (400, 409, etc.)

    if offline_fallback and payload is not None:
        _queue_offline(method, endpoint, payload)
    return None


# =============================================================================
# ENDPOINTS UTILISÉS PAR LE RASPBERRY PI
# =============================================================================

def log_recycled_product(machine_mongo_id: str, obj_type: str, weight_kg: float) -> dict | None:
    """
    Enregistre un objet recyclé dans le backend.
    Déclenche automatiquement la MAJ du bac + notifications (logique backend).
    """
    payload = {
        "machine": machine_mongo_id,
        "type": obj_type,           # 'PET' ou 'ALU'
        "weight_kg": weight_kg
    }
    result = _request("POST", "/recycled-products", payload)
    if result:
        logger.info(f"API : Produit loggé — {obj_type} {weight_kg}kg")
    return result


def update_bin_level(bin_id: str, current_fill_kg: float) -> dict | None:
    """
    Force la mise à jour du niveau d'un bac (via capteur ultrason).
    Complète la MAJ automatique déclenchée par log_recycled_product.
    """
    payload = {"current_fill_kg": current_fill_kg}
    result = _request("PATCH", f"/bins/{bin_id}", payload)
    if result:
        logger.info(f"API : Niveau bac {bin_id} → {current_fill_kg} kg")
    return result


def set_machine_status(machine_id: str, status: str) -> dict | None:
    """
    Met à jour le statut de la machine (actif / inactif / en_panne).
    """
    payload = {"status": status}
    result = _request("PATCH", f"/machines/{machine_id}/status", payload)
    if result:
        logger.info(f"API : Statut machine '{machine_id}' → {status}")
    return result


def get_machine_info(machine_id: str) -> dict | None:
    """
    Récupère les infos de la machine (bacs, capacité, _id MongoDB).
    Utile au démarrage pour récupérer les IDs MongoDB des bacs.
    """
    return _request("GET", f"/machines/{machine_id}")


def heartbeat():
    """
    Signale que la machine est en ligne (last_online_at).
    À appeler toutes les 5 minutes depuis un thread séparé.
    """
    set_machine_status(MACHINE_ID, "actif")
    flush_offline_queue()
