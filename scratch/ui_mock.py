# scratch/ui_mock.py
# Ce script simule l'application Flutter pour vérifier que la machine RVM envoie bien les données.
# Lance-le dans un terminal séparé : python scratch/ui_mock.py

import websocket
import json

def on_message(ws, message):
    data = json.loads(message)
    print(f"\n[FLUTTER REÇOIT] -> {data}")

def on_error(ws, error):
    print(f"[ERREUR] {error}")

def on_close(ws, close_status_code, close_msg):
    print("### Connexion fermée ###")

def on_open(ws):
    print("=== Connecté à la Machine RVM (WebSocket 9000) ===")

if __name__ == "__main__":
    # pip install websocket-client
    ws = websocket.WebSocketApp("ws://127.0.0.1:9000",
                              on_open=on_open,
                              on_message=on_message,
                              on_error=on_error,
                              on_close=on_close)
    ws.run_forever()
