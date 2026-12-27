from __future__ import annotations
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent
VENDOR = APP / "vendor"
if VENDOR.is_dir() and str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

import websocket

API_BASE = os.environ.get(
    "DARKZ_API_URL",
    "https://darkz-chess-api.enzolas140.workers.dev"
).rstrip("/")

class OnlineError(RuntimeError):
    pass

class OnlineClient:
    def __init__(self, token: str, websocket_factory=None):
        self.token = str(token or "")
        self._lock = threading.Lock()
        self._ws = None
        self._active = False
        self._receiver = None
        self._game_id = ""
        self._generation = 0
        self._websocket_factory = websocket_factory or websocket.create_connection

    def _is_current(self, game_id: str, generation: int) -> bool:
        return (
            self._active
            and self._game_id == game_id
            and self._generation == generation
        )

    def _request(self, path: str, method: str = "GET", payload: dict | None = None, timeout: int = 15) -> dict:
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Accept": "application/json",
            "User-Agent": "DARKZ-CHESS-R36S/0.3.0-dev",
            "Authorization": "Bearer " + self.token,
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(API_BASE + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
                message = str(body.get("error") or ("HTTP " + str(exc.code)))
            except Exception:
                message = "Servidor respondeu HTTP " + str(exc.code)
            raise OnlineError(message) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OnlineError("Não foi possível conectar ao servidor: " + str(exc)) from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise OnlineError("O servidor retornou uma resposta inválida.") from None
        if not isinstance(result, dict):
            raise OnlineError("Resposta inesperada do servidor.")
        return result

    def join_matchmaking(self, mode: str = "casual") -> dict:
        selected_mode = str(mode or "casual").strip().lower()
        if selected_mode not in ("ranked", "casual"):
            raise ValueError("Matchmaking mode must be ranked or casual.")
        return self._request(
            "/api/matchmaking/join",
            "POST",
            {
                "base_ms": 600000,
                "increment_ms": 0,
                "mode": selected_mode,
            },
            20,
        )

    def matchmaking_status(self) -> dict:
        return self._request("/api/matchmaking/status", timeout=12)

    def cancel_matchmaking(self) -> dict:
        return self._request("/api/matchmaking/cancel", "POST", {}, 12)

    def connect_game(self, game_id: str, emit) -> None:
        self.stop_game()
        game_id = str(game_id)
        with self._lock:
            self._generation += 1
            generation = self._generation
            self._active = True
            self._game_id = game_id
            self._receiver = threading.Thread(
                target=self._receive_loop,
                args=(game_id, generation, emit),
                name="darkz-chess-websocket",
                daemon=True,
            )
            receiver = self._receiver
        receiver.start()

    def _receive_loop(self, game_id: str, generation: int, emit) -> None:
        attempt = 0
        while self._is_current(game_id, generation):
            ws = None
            try:
                host = API_BASE.split("://", 1)[1]
                url = "wss://" + host + "/ws/game/" + game_id
                ws = self._websocket_factory(
                    url,
                    header=["Authorization: Bearer " + self.token],
                    timeout=12,
                    enable_multithread=True,
                    suppress_origin=True,
                )
                ws.settimeout(2)
                with self._lock:
                    if not self._is_current(game_id, generation):
                        ws.close()
                        return
                    self._ws = ws
                attempt = 0
                emit("ws_status", "connected", "")
                while self._is_current(game_id, generation):
                    try:
                        message = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        continue
                    if message is None:
                        raise OnlineError("Conexão encerrada pelo servidor.")
                    try:
                        payload = json.loads(message)
                    except (TypeError, ValueError):
                        continue
                    if isinstance(payload, dict):
                        emit("ws_message", payload, "")
            except Exception as exc:
                if not self._is_current(game_id, generation):
                    break
                emit("ws_status", "reconnecting", str(exc))
                attempt += 1
                if attempt > 8:
                    emit("ws_status", "error", "A conexão da partida caiu. Pressione B para tentar novamente.")
                    break
                time.sleep(min(15, 1 + (2 ** min(attempt - 1, 4))))
            finally:
                with self._lock:
                    if self._ws is ws:
                        self._ws = None
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass
        with self._lock:
            if self._generation == generation:
                self._active = False
                self._game_id = ""

    def send_game(self, payload: dict) -> bool:
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            ws = self._ws
            if not ws or not self._active:
                return False
            try:
                ws.send(data)
                return True
            except Exception:
                return False

    def stop_game(self) -> None:
        with self._lock:
            self._generation += 1
            self._active = False
            self._game_id = ""
            ws = self._ws
            self._ws = None
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    def close(self) -> None:
        self.stop_game()
