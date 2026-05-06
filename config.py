# =============================================================================
# config.py — Configuration Centrale de la Machine RVM
# =============================================================================
# Tous les paramètres modifiables sont ici.
# NE PAS hardcoder des valeurs dans les autres fichiers.
# =============================================================================

# ─── Identifiant de cette machine (doit correspondre au machine_id du backend) ───
MACHINE_ID = "RVM-001"

# ─── URL du Backend RVM ───────────────────────────────────────────────────────
# En production (Render) :
# API_BASE_URL = "https://rvm-backend.onrender.com"
# En local (développement) :
API_BASE_URL = "http://192.168.1.100:3000"   # ← Changer par l'IP de ton serveur

# ─── Interface Locale (Flutter) ───────────────────────────────────────────────
WS_PORT = 9000  # Port WebSocket pour communiquer avec l'app UI Flutter

# ─── Timeout réseau (secondes) ────────────────────────────────────────────────
API_TIMEOUT = 10
API_RETRY_COUNT = 3

# =============================================================================
# GPIO PINS (BCM numbering — utilise le numéro après "GPIO")
# =============================================================================

# ─── RC522 RFID (SPI0) ────────────────────────────────────────────────────────
# Connexion via SPI, géré automatiquement par la lib mfrc522
RFID_RST_PIN = 25        # GPIO25 → Pin physique 22

# ─── HX711 Capteur de Poids ───────────────────────────────────────────────────
WEIGHT_DT_PIN  = 5       # GPIO5  → Pin physique 29  (Data)
WEIGHT_SCK_PIN = 6       # GPIO6  → Pin physique 31  (Clock)

# ─── HC-SR04 Bac PET (Ultrason) ───────────────────────────────────────────────
ULTRASONIC_PET_TRIG = 17  # GPIO17 → Pin physique 11
ULTRASONIC_PET_ECHO = 27  # GPIO27 → Pin physique 13

# ─── HC-SR04 Bac ALU (Ultrason) ───────────────────────────────────────────────
ULTRASONIC_ALU_TRIG = 22  # GPIO22 → Pin physique 15
ULTRASONIC_ALU_ECHO = 23  # GPIO23 → Pin physique 16

# ─── Moteur Pas à Pas 28BYJ-48 (via ULN2003) ─────────────────────────────────
MOTOR_PINS = [12, 13, 16, 26]  # GPIO12, 13, 16, 26 → Pins 32, 33, 36, 37
MOTOR_STEP_DELAY = 0.002        # Délai entre pas (secondes) — vitesse rotation

# =============================================================================
# PARAMÈTRES MÉTIER
# =============================================================================

# ─── Calcul des Points ────────────────────────────────────────────────────────
POINTS_PER_KG = {
    "PET": 10,   # 10 points par kg de plastique
    "ALU": 20,   # 20 points par kg d'aluminium
}

# ─── Taille des Bacs (en cm — hauteur intérieure du bac) ─────────────────────
BIN_HEIGHT_CM = {
    "PET": 80,   # hauteur du bac PET en centimètres
    "ALU": 80,   # hauteur du bac ALU en centimètres
}

# ─── Zone "objet présent" pour le capteur ultrason ────────────────────────────
# Si la distance mesurée est < OBJECT_DETECTION_THRESHOLD_CM, un objet est present
OBJECT_DETECTION_THRESHOLD_CM = 15

# ─── Calibration Balance ──────────────────────────────────────────────────────
# Valeur à ajuster lors de la calibration physique (run weight.py --calibrate)
WEIGHT_REFERENCE_UNIT = -7050   # Exemple, à calibrer sur ta balance

# ─── Seuil de confiance YOLO ──────────────────────────────────────────────────
YOLO_CONFIDENCE_THRESHOLD = 0.6  # Minimum 60% de confiance pour accepter le tri

# ─── Chemin vers le modèle YOLO ───────────────────────────────────────────────
YOLO_MODEL_PATH = "models/rvm_yolo.pt"

# ─── Stockage local offline (SQLite) ──────────────────────────────────────────
OFFLINE_DB_PATH = "offline_queue.db"

# ─── Délais de la machine à états (secondes) ─────────────────────────────────
TIMEOUT_SCAN      = 30   # Attendre le scan RFID
TIMEOUT_INSERT    = 20   # Attendre l'insertion de l'objet après scan
TIMEOUT_DETECTION = 10   # Attendre la détection YOLO
TIMEOUT_WEIGHING  = 5    # Attendre stabilisation de la balance

# ─── Nombre de pas moteur pour aiguillage ─────────────────────────────────────
MOTOR_STEPS_PET = 512    # Demi-tour → vers le bac PET
MOTOR_STEPS_ALU = -512   # Demi-tour inverse → vers le bac ALU
