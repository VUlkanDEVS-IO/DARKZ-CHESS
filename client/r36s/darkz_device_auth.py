from __future__ import annotations

import queue
import sys
import threading
import time
from pathlib import Path

import darkz_auth

APP_DIR = Path(__file__).resolve().parent
VENDOR_DIR = APP_DIR / "vendor"
if str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))

import qrcode
from qrcode.constants import ERROR_CORRECT_M


def build_qr_matrix(value):
    """Return a square bool matrix including QR quiet-zone border."""
    if not isinstance(value, str) or not value.startswith("https://"):
        raise ValueError("DARK LOGIN QR URLs must use HTTPS.")
    code = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=1, border=4)
    code.add_data(value, optimize=0)
    code.make()
    matrix = code.get_matrix()
    if not matrix or any(len(row) != len(matrix) for row in matrix):
        raise RuntimeError("QR encoder returned a non-square matrix.")
    return tuple(tuple(bool(cell) for cell in row) for row in matrix)


class DeviceLoginFlow:
    """Creates a one-use device challenge and polls until it is authorized."""

    def __init__(self, api_base=None):
        self.api_base = (api_base or darkz_auth.API_BASE).rstrip("/")
        self._events = queue.Queue()
        self._generation = 0
        self._stop = threading.Event()
        self._thread = None

    def _emit(self, event):
        self._events.put(dict(event))

    def poll_event(self):
        try:
            return self._events.get_nowait()
        except queue.Empty:
            return None

    def start(self):
        self._stop.set()
        # Drop already-queued events so a restarted flow cannot display an old QR.
        while True:
            try:
                self._events.get_nowait()
            except queue.Empty:
                break
        self._generation += 1
        generation = self._generation
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(generation, self._stop), daemon=True,
            name="darkz-device-login"
        )
        self._thread.start()

    def shutdown(self):
        self._stop.set()
        self._generation += 1

    def _active(self, generation, stop_event):
        return generation == self._generation and not stop_event.is_set()

    def _run(self, generation, stop_event):
        try:
            challenge = darkz_auth._read_json(
                "/api/device/start", "POST",
                payload={"device_label": "R36S / ArkOS"}, timeout=15
            )
            required = ("device_code", "user_code", "verification_uri_complete")
            if any(not challenge.get(key) for key in required):
                raise darkz_auth.AuthError("O servidor não retornou um QR válido.")
            if not str(challenge["verification_uri_complete"]).startswith("https://"):
                raise darkz_auth.AuthError("O endereço do DARK LOGIN não é seguro.")
            if not self._active(generation, stop_event):
                return
            interval = max(2, min(10, int(challenge.get("interval") or 3)))
            expires_in = max(30, min(600, int(challenge.get("expires_in") or 600)))
            deadline = time.monotonic() + expires_in
            self._emit({"type": "challenge", "challenge": challenge})
        except Exception as exc:
            if self._active(generation, stop_event):
                self._emit({"type": "error", "message": str(exc)})
            return

        last_network_notice = 0.0
        while self._active(generation, stop_event):
            if time.monotonic() >= deadline:
                self._emit({"type": "expired", "message": "O QR expirou. Pressione B para gerar outro."})
                return
            try:
                result = darkz_auth._read_json(
                    "/api/device/poll", "POST",
                    payload={"device_code": challenge["device_code"]}, timeout=12
                )
                state = str(result.get("status") or "")
                if state == "authorization_pending":
                    interval = max(interval, int(result.get("interval") or interval))
                elif state == "slow_down":
                    interval = min(15, interval + 5)
                elif state == "authorized":
                    token = str(result.get("token") or "")
                    user = result.get("user")
                    if len(token) < 30 or not isinstance(user, dict):
                        raise darkz_auth.AuthError("O servidor devolveu uma sessão inválida.")
                    darkz_auth.save_session(token, user)
                    self._emit({"type": "authorized", "token": token, "user": user})
                    return
                elif state in ("denied", "expired", "consumed"):
                    self._emit({"type": state, "message": "Solicitação " + state + ". Pressione B para tentar novamente."})
                    return
            except darkz_auth.AuthError as exc:
                message = str(exc)
                if "HTTP 410" in message:
                    self._emit({"type": "expired", "message": "O QR expirou. Pressione B para gerar outro."})
                    return
                now = time.monotonic()
                if now - last_network_notice >= 12:
                    self._emit({"type": "status", "message": "Sem resposta do servidor. Tentando novamente..."})
                    last_network_notice = now
            except Exception as exc:
                now = time.monotonic()
                if now - last_network_notice >= 12:
                    self._emit({"type": "status", "message": "Falha temporária: " + str(exc)[:48]})
                    last_network_notice = now
            stop_event.wait(interval)
