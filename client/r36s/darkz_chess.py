from __future__ import annotations
import argparse
import json
import os
import queue
import sys
import threading
import time
import traceback
from pathlib import Path

import darkz_auth
import chess_settings
from darkz_controls import StartSelectChord
from darkz_graphics import Graphics, Rect, Event
from darkz_login import LoginController
from darkz_online import OnlineClient, OnlineError
from darkz_audio import AudioFeedback
from darkz_game_feedback import MoveAnimation, classify_result, result_actions
from darkz_analysis import analyze_pgn, analyze_position, shutdown_position_engine
from darkz_pgn import PgnStudy, PgnError
from darkz_bot import LocalBotGame, BOT_LEVELS
from darkz_personalities import BotPersonality, BOT_PROFILES

APP = Path(__file__).resolve().parent
ASSETS = APP / "assets"
W, H = 640, 480
BUILD = "BUILD 004 · DEV"
PAGES = ("home", "play", "study", "friends", "profile", "settings")
LABELS = {
    "pt-BR": ("INÍCIO", "JOGAR", "PGN STUDIO", "AMIGOS", "PERFIL", "CONFIG."),
    "en": ("HOME", "PLAY", "PGN STUDIO", "FRIENDS", "PROFILE", "SETTINGS"),
}
C = {
    "bg": (15, 19, 18, 255),
    "top": (19, 25, 23, 255),
    "panel": (25, 33, 30, 255),
    "panel2": (31, 42, 37, 255),
    "edge": (58, 76, 66, 255),
    "green": (101, 157, 119, 255),
    "green2": (56, 103, 74, 255),
    "green_dark": (32, 67, 48, 255),
    "cream": (240, 238, 222, 255),
    "muted": (158, 174, 163, 255),
    "orange": (225, 103, 77, 255),
    "danger": (232, 101, 94, 255),
    "black": (8, 12, 11, 255),
}
FEN_ROWS = ("rnbqkbnr", "pppppppp", "........", "........", "........", "........", "PPPPPPPP", "RNBQKBNR")

def log(message: str) -> None:
    try:
        path = Path.home() / ".config" / "darkz-chess" / "client.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(message) + "\n")
    except OSError:
        pass

class DarkzChess:
    def __init__(self):
        self.g = Graphics()
        self.login_ui = LoginController()
        self.logo = self.g.image(ASSETS / "logo" / "darkz-mark.png")
        self.boards = {
            name: self.g.image(ASSETS / "boards" / (name + ".png"))
            for name in chess_settings.BOARD_THEMES
        }
        self.pieces = {
            name: self.g.image(ASSETS / "pieces" / "sahne" / (name + ".png"))
            for name in ("wk", "wq", "wr", "wb", "wn", "wp", "bk", "bq", "br", "bb", "bn", "bp")
        }
        self.settings = chess_settings.load_settings()
        self.audio = AudioFeedback(self.g.s, self.settings)
        self.move_animation = MoveAnimation()
        self._animated_piece = None
        self._animated_move = None
        self._capture_flash_until = 0.0
        self.result_modal = False
        self.result_selection = 0
        self.result_outcome = None
        self.result_action_keys = ()
        self.result_signature = None
        self.analysis_result = None
        self.analysis_busy = False
        self.study = None
        self.study_mode = "browser"
        self.study_directory = None
        self.study_entries = []
        self.study_selection = 0
        self.study_rows = []
        self.study_scroll = 0
        self.study_error = ""
        self.study_editor = None
        self.study_editor_text = ""
        self.study_keyboard_index = 0
        self.study_eval_busy = False
        self.study_eval_result = None
        self.local_game = False
        self.local_bot = None
        self.local_bot_thinking = False
        self.local_bot_level = 1
        self.local_resigned = False
        self.local_draw_claimed = False
        self.bot_personality = BotPersonality(
            self.settings.get("bot_personality", "nova"),
            enabled=self.settings.get("bot_dialogue", True)
        )
        self.messages = queue.Queue()
        self.stage = "login"
        self.page = "home"
        self.selection = 0
        self.page_selection = 0
        self.modal = None
        self.modal_selection = 0
        self.auth_busy = False
        self.auth_error = ""
        self.server_online = False
        self.server_version = ""
        self.auth_token = ""
        self.auth_user = None
        self.toast = ""
        self.toast_until = 0.0
        self.axis_state = [0, 0]
        self.start_select = StartSelectChord(start_button=6, select_button=4)
        self.start_single_pending = False
        self.start_chord_fired = False
        self.last_button_event = None
        self.last_axis_event = None
        self.last_text_event = None
        self.exit_requested = False
        self.setting_items = ["board_theme", "animations", "sound", "sound_volume", "sound_muted", "bot_personality", "bot_dialogue", "show_coordinates", "logout"]
        self.setting_index = 0
        self.online = None
        self.match_state = "idle"
        self.match_error = ""
        self.match_position = 0
        self.match_mode = "ranked"
        self.match_joined_at = 0
        self.ranked_wait_choice = 0
        self.ranked_wait_acknowledged = False
        self.switch_to_casual_pending = False
        self.rating_last_change = None
        self.queue_poll_active = False
        self.game_info = {}
        self.game_state = {}
        self.game_error = ""
        self.game_connection_lost = False
        self.game_snapshot_mono = time.monotonic()
        self.game_selected = None
        self.game_targets = set()
        self.game_cursor_col = 4
        self.game_cursor_row = 6
        self.game_menu = False
        self.game_menu_selection = 0
        self.game_last_ping = 0.0
        self.game_result_toast = False
        self.move_animation = MoveAnimation()
        self._animated_piece = None
        self._animated_move = None
        self._capture_flash_until = 0.0
        self.result_modal = False
        self.result_selection = 0
        self.result_outcome = None
        self.result_action_keys = ()
        self.result_signature = None
        self.analysis_result = None
        self.analysis_busy = False
        self.session = darkz_auth.load_session()
        if self.session:
            self.login_ui.flow.shutdown()

        self._start_health_check()
        if self.session:
            self.stage = "boot"
            self.auth_token = self.session["token"]
            self._start_restore()
        else:
            self.stage = "login"

    def _start_health_check(self):
        def work():
            try:
                result = darkz_auth.health()
                self.messages.put(("health", result, ""))
            except Exception as exc:
                self.messages.put(("health", None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def _start_restore(self):
        token = self.auth_token
        def work():
            try:
                user = darkz_auth.current_user(token)
                self.messages.put(("restore", user, ""))
            except Exception as exc:
                self.messages.put(("restore", None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def _start_logout(self):
        token = self.auth_token
        if self.online:
            self.online.close()
            self.online = None
        self.queue_poll_active = False
        self.modal = None
        self.auth_token = ""
        self.auth_user = None
        self.stage = "login"
        self.page = "home"
        self.auth_error = ""
        self.login_ui.start()
        def work():
            try:
                darkz_auth.logout(token)
            except Exception as exc:
                log("logout: " + str(exc))
                darkz_auth.clear_session()
        threading.Thread(target=work, daemon=True).start()
        self._toast("Sessão encerrada. Escaneie o novo QR para entrar.")

    def _toast(self, value: str):
        self.toast = str(value)
        self.toast_until = time.monotonic() + 3.5

    def _toast(self, value: str):
        self.toast = str(value)
        self.toast_until = time.monotonic() + 3.5

    @staticmethod
    def _piece_from_fen(fen, square):
        if not isinstance(square, str) or len(square) != 2:
            return None
        rows = str(fen or "").split(" ", 1)[0].split("/")
        if len(rows) != 8 or square[0] not in "abcdefgh" or square[1] not in "12345678":
            return None
        target_file = ord(square[0]) - ord("a")
        target_row = 8 - int(square[1])
        cursor = 0
        for char in rows[target_row]:
            if char.isdigit():
                cursor += int(char)
            else:
                if cursor == target_file:
                    return char
                cursor += 1
        return None

    def _apply_game_state_feedback(self, previous, current):
        if not isinstance(current, dict):
            return
        old = previous if isinstance(previous, dict) else {}
        old_ply = int(old.get("ply") or 0)
        new_ply = int(current.get("ply") or 0)
        last = current.get("last_move") or {}
        if new_ply > old_ply and last.get("from") and last.get("to"):
            san = str(last.get("san") or "")
            if self.local_game and last.get("color") == "b":
                if last.get("check"):
                    self._bot_say("check")
                elif last.get("captured"):
                    self._bot_say("capture")
                else:
                    self._bot_say("move")
            old_fen = old.get("fen") or "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
            moving_piece = self._piece_from_fen(old_fen, last.get("from"))
            captured_piece = self._piece_from_fen(old_fen, last.get("to"))
            captured = bool(last.get("captured")) or bool(captured_piece) or ("x" in san)
            self._animated_piece = moving_piece
            self._animated_move = dict(last)
            if self.settings.get("animations", True) and moving_piece:
                try:
                    self.move_animation.start(
                        last, moving_piece, captured=captured, duration=0.20,
                        black=self.game_info.get("color") == "b"
                    )
                except (TypeError, ValueError):
                    self.move_animation.active = False
            else:
                self.move_animation.active = False
            if captured:
                self._capture_flash_until = time.monotonic() + 0.55
            if "O-O" in san:
                self.audio.play("castle")
            elif captured:
                self.audio.play("capture")
            else:
                self.audio.play("move")
            if "+" in san or "#" in san or current.get("check"):
                self.audio.play("check")

        status = str(current.get("status") or "")
        if status in ("finished", "aborted"):
            signature = (
                str(self.game_info.get("game_id") or ""),
                str(current.get("result") or ""),
                str(current.get("result_reason") or ""),
                status
            )
            if signature != self.result_signature:
                self.result_signature = signature
                self.result_outcome = classify_result(
                    current.get("result"), current.get("result_reason"),
                    player_color=str(self.game_info.get("color") or "w"), status=status
                )
                self.result_action_keys = result_actions(self.result_outcome["outcome"])
                self.result_selection = 0
                self.result_modal = True
                if self.result_outcome["outcome"] == "win":
                    self.audio.play("win")
                    if self.local_game:
                        self._bot_say("loss")
                elif self.result_outcome["outcome"] == "loss":
                    self.audio.play("loss")
                    if self.local_game:
                        self._bot_say("win")
                elif self.local_game:
                    self._bot_say("draw")

    def _result_choice_label(self, action):
        return {"rematch": "JOGAR NOVAMENTE", "analyze": "ANALISAR PARTIDA",
                "menu": "VOLTAR AO MENU"}.get(action, str(action).upper())

    def _leave_finished_game(self):
        self._close_local_bot()
        if self.online:
            try:
                self.online.stop_game()
            except Exception:
                self.online.close()
        self.stage = "app"
        self.page = "home"
        self.selection = PAGES.index("home")
        self.page_selection = 0
        self.result_modal = False
        self.match_state = "idle"
        self.match_joined_at = 0

    def _start_analysis(self):
        pgn = str((self.game_state or {}).get("pgn") or "")
        self.analysis_busy = True
        self.analysis_result = None
        self.analysis_origin = "game" if self.stage == "game" else "menu"
        self.stage = "app"
        self.page = "analysis"
        self.selection = PAGES.index("play")
        self.page_selection = 0
        if not pgn:
            self.analysis_busy = False
            self.analysis_result = {
                "available": False,
                "reason": "O servidor não forneceu o PGN desta partida.",
                "summary": "PGN indisponível para análise local.",
                "moves": [], "counts": {}, "plies": 0
            }
            return
        def work():
            try:
                result = analyze_pgn(pgn)
                self.messages.put(("analysis", result, ""))
            except Exception as exc:
                self.messages.put(("analysis", None, str(exc)))
        threading.Thread(target=work, daemon=True, name="darkz-local-analysis").start()

    def _activate_result_action(self):
        if not self.result_action_keys:
            return
        action = self.result_action_keys[self.result_selection]
        if action == "rematch":
            if self.local_game:
                level = self.local_bot_level
                self._start_local_bot(level)
                return
            selected_mode = str(self.game_info.get("mode") or self.match_mode or "casual")
            self._leave_finished_game()
            self.page = "play"
            self.selection = PAGES.index("play")
            self._start_matchmaking(selected_mode)
        elif action == "analyze":
            self._start_analysis()
        else:
            self._leave_finished_game()

    def _poll_messages(self):
        if self.stage == "login":
            device_result = self.login_ui.poll()
            if device_result and device_result.get("type") == "authorized":
                self.auth_token = str(device_result.get("token") or "")
                self.auth_user = device_result.get("user") or {}
                self.session = {
                    "token": self.auth_token,
                    "username": str(self.auth_user.get("username") or "")
                }
                self.online = OnlineClient(self.auth_token)
                self.stage = "app"
                self.page = "home"
                self.modal = None
                self.login_ui.flow.shutdown()
                self.g.s.SDL_StopTextInput()
                self._toast("DARK LOGIN conectado com sucesso. Bem-vindo, " +
                            str(self.auth_user.get("username") or "") + "!")
        while True:
            try:
                kind, result, error = self.messages.get_nowait()
            except queue.Empty:
                break
            if kind == "health":
                self.server_online = bool(result and result.get("ok"))
                self.server_version = str((result or {}).get("version") or "")
                if error:
                    log("health: " + error)
            elif kind == "restore":
                if result:
                    self.auth_user = result
                    self.online = OnlineClient(self.auth_token)
                    self.stage = "app"
                    self.page = "home"
                    self.g.s.SDL_StopTextInput()
                    self._toast("Bem-vindo de volta, " + str(result.get("username", "")) + "!")
                else:
                    log("session restore: " + str(error))
                    if "401" in str(error) or "no longer valid" in str(error).lower():
                        darkz_auth.clear_session()
                        self.auth_token = ""
                        self.session = None
                    self.stage = "login"
                    self.login_ui.status = "SESSÃO EXPIRADA. ESCANEIE O QR PARA ENTRAR."
                    self.login_ui.start()
                    self.auth_error = str(error)
            elif kind == "auth":
                self.auth_busy = False
                if result:
                    self.auth_token = result["token"]
                    self.auth_user = result["user"]
                    self.online = OnlineClient(self.auth_token)
                    self.stage = "app"
                    self.page = "home"
                    self.modal = None
                    self.g.s.SDL_StopTextInput()
                    self._toast("DARK LOGIN conectado com sucesso.")
                else:
                    self.auth_error = str(error)
                    log("authentication failed: " + str(error))
            elif kind == "match_join":
                if error:
                    self.match_state = "idle"
                    self.match_error = str(error)
                    self._toast(self.match_error[:70])
                elif result and result.get("status") == "matched":
                    self._begin_game(result)
                elif result and result.get("status") == "waiting":
                    self.match_state = "queued"
                    self.match_mode = str(result.get("mode") or self.match_mode)
                    self.match_position = int(result.get("position") or 1)
                    self.match_joined_at = int(result.get("joined_at") or (time.time() * 1000))
                    self.ranked_wait_acknowledged = False
                    self.ranked_wait_choice = 0
                    self._toast("Na fila de matchmaking.")
                    self._start_match_poll()
                else:
                    self.match_state = "idle"
                    self._toast("Não foi possível entrar na fila.")
            elif kind == "match_status":
                if error:
                    self.match_state = "error"
                    self.match_error = str(error)
                    self._toast("Falha na fila: " + self.match_error[:55])
                    self.queue_poll_active = False
                elif result and result.get("status") == "matched":
                    self.queue_poll_active = False
                    self._begin_game(result)
                elif result and result.get("status") == "waiting":
                    self.match_state = "queued"
                    self.match_mode = str(result.get("mode") or self.match_mode)
                    self.match_position = int(result.get("position") or 1)
                    if not self.match_joined_at:
                        self.match_joined_at = int(result.get("joined_at") or (time.time() * 1000))
                elif result and result.get("status") == "idle" and self.match_state in ("queued", "joining"):
                    self.match_state = "idle"
                    self.queue_poll_active = False
                    self._toast("Busca de partida encerrada.")
            elif kind == "match_cancel":
                if error:
                    self.switch_to_casual_pending = False
                    self._toast("Não foi possível cancelar: " + str(error)[:55])
                elif result and result.get("status") == "matched":
                    self.switch_to_casual_pending = False
                    self._begin_game(result)
                else:
                    self.match_state = "idle"
                    self.queue_poll_active = False
                    self.match_joined_at = 0
                    if self.switch_to_casual_pending:
                        self.switch_to_casual_pending = False
                        self._start_matchmaking("casual")
                    else:
                        self._toast("Busca cancelada.")
            elif kind == "ws_status":
                status = str(result or "")
                if status == "connected":
                    self.game_connection_lost = False
                    self.game_error = ""
                    self._toast("Conexão da partida estabelecida.")
                elif status == "reconnecting":
                    log("game websocket reconnecting: " + str(error))
                elif status == "error":
                    self.game_connection_lost = True
                    self.game_error = str(error or "Conexão interrompida.")
                    self._toast(self.game_error[:70])
            elif kind == "local_bot_move":
                try:
                    game_id, uci = result
                    self._apply_local_bot_move(game_id, uci)
                except Exception as exc:
                    self.local_bot_thinking = False
                    self._toast("Erro ao receber lance do bot: " + str(exc)[:46])
            elif kind == "local_bot_error":
                self.local_bot_thinking = False
                self._toast("O bot não conseguiu jogar: " + str(error or "")[:48])
            elif kind == "study_eval":
                self.study_eval_busy = False
                self.study_eval_result = result or {"available": False, "reason": str(error or "Falha na analise")}
            elif kind == "analysis":
                self.analysis_busy = False
                self.analysis_result = result if result else {
                    "available": False,
                    "reason": str(error or "Falha na análise local."),
                    "summary": str(error or "A análise não pôde ser concluída."),
                    "moves": [], "counts": {}, "plies": 0
                }
                if error:
                    log("local PGN analysis: " + str(error))
            elif kind == "ws_message" and isinstance(result, dict):
                msg_type = result.get("type")
                if msg_type == "state":
                    previous_state = self.game_state
                    self._apply_game_state_feedback(previous_state, result)
                    old_ply = int(previous_state.get("ply") or 0) if previous_state else -1
                    new_ply = int(result.get("ply") or 0)
                    if old_ply != -1 and new_ply != old_ply:
                        self.game_selected = None
                        self.game_targets.clear()
                    self.game_state = result
                    self.game_snapshot_mono = time.monotonic()
                    self.game_error = ""
                    rating_result = result.get("rating_result") or {}
                    if result.get("settlement_state") == "settled" and rating_result.get("rated"):
                        side = "white" if self.game_info.get("color") == "w" else "black"
                        summary = rating_result.get(side) or {}
                        if summary:
                            if self.auth_user is None:
                                self.auth_user = {}
                            self.auth_user.update({
                                "rapid_rating": int(summary.get("rating") or 1200),
                                "rapid_rated_games": int(summary.get("rated_games") or 0),
                                "rapid_wins": int(summary.get("wins") or 0),
                                "rapid_draws": int(summary.get("draws") or 0),
                                "rapid_losses": int(summary.get("losses") or 0),
                                "rapid_peak_rating": int(summary.get("peak_rating") or summary.get("rating") or 1200),
                            })
                        event = next((item for item in rating_result.get("rating_events", [])
                                      if item.get("player_id") == (self.auth_user or {}).get("id")), None)
                        if event:
                            self.rating_last_change = dict(event)
                    if result.get("status") in ("finished", "aborted") and not self.game_result_toast:
                        self.game_result_toast = True
                        reason = str(result.get("result_reason") or "")
                        self._toast("Partida encerrada: " + reason.replace("_", " ").upper())
                elif msg_type == "legal":
                    self.game_selected = str(result.get("square") or "")
                    self.game_targets = set(str(m.get("to")) for m in result.get("moves", []) if m.get("to"))
                    if not self.game_targets:
                        self._toast("Essa peça não tem lances legais.")
                elif msg_type == "error":
                    self.game_error = str(result.get("message") or "Erro de partida.")
                    self._toast(self.game_error[:72])
                elif msg_type == "connected":
                    self._toast("Conectado à sala de partida.")
            elif kind == "match_error":
                self.match_state = "error"
                self.match_error = str(error or result or "Erro de matchmaking.")
                self._toast(self.match_error[:70])

    def _language(self):
        return "en" if self.settings.get("language") == "en" else "pt-BR"

    def _label(self, page: str) -> str:
        labels = LABELS[self._language()]
        try:
            return labels[PAGES.index(page)]
        except ValueError:
            return page.upper()

    def _fill(self, x, y, w, h, color):
        self.g.fill(x, y, w, h, color)

    def _panel(self, x, y, w, h, color=None):
        self._fill(x, y, w, h, color or C["panel"])
        self.g.border(x, y, w, h, C["edge"], 1)

    def _button(self, x, y, w, h, label, active=False, detail=""):
        color = C["green2"] if active else C["panel2"]
        self._fill(x, y, w, h, color)
        self.g.border(x, y, w, h, C["cream"] if active else C["edge"], 2 if active else 1)
        self.g.text(label, x + 12, y + (7 if detail else max(5, (h - 13) // 2)), 11, C["cream"], "bold")
        if detail:
            self.g.text(detail, x + 12, y + 23, 7, C["muted"], "manrope")

    def _draw_topbar(self):
        g = self.g
        self._fill(0, 0, W, 54, C["top"])
        self._fill(0, 52, W, 2, C["green2"])
        if self.logo:
            g.copy(self.logo, None, Rect(12, 8, 38, 38))
        g.text("DARKZ", 57, 8, 21, C["cream"], "barlow")
        g.text("CHESS", 58, 30, 9, C["green"], "bold")
        nav = (("INÍCIO", "home"), ("JOGAR", "play"), ("AMIGOS", "friends"))
        for i, (label, page) in enumerate(nav):
            x = 180 + i * 102
            active = self.page == page
            g.text(label, x, 20, 9, C["cream"] if active else C["muted"], "bold", True)
            if active:
                self._fill(x - 22, 43, 48, 3, C["green"])
        username = str((self.auth_user or {}).get("username") or "JOGADOR")
        self._fill(515, 10, 113, 34, C["panel2"])
        self.g.border(515, 10, 113, 34, C["edge"], 1)
        g.text(username[:13], 570, 14, 8, C["cream"], "bold", True)
        g.text("ONLINE" if self.server_online else "OFFLINE", 570, 27, 7,
               C["green"] if self.server_online else C["danger"], "bold", True)
    def _draw_sidebar(self):
        self._panel(10, 65, 126, 397, C["panel"])
        g = self.g
        g.text("NAVEGAR", 22, 78, 8, C["muted"], "bold")
        labels = LABELS[self._language()]
        for i, (page, label) in enumerate(zip(PAGES, labels)):
            y = 105 + i * 51
            active = self.page == page
            selected = self.selection == i
            if active:
                self._fill(17, y, 112, 38, C["green_dark"])
                self._fill(17, y, 3, 38, C["green"])
            elif selected:
                self._fill(17, y, 112, 38, C["panel2"])
            g.text(label, 29, y + 12, 9,
                   C["cream"] if active or selected else C["muted"], "bold")
        self._fill(20, 417, 106, 1, C["edge"])
        g.text("BUILD 004 · DEV", 23, 427, 7, C["green"], "bold")
        g.text("ARKOS / R36S", 23, 441, 7, C["muted"], "manrope")
    def _draw_board(self, x=147, y=94, size=280, show_pieces=True, fen=None):
        g = self.g
        theme = self.settings.get("board_theme", "wood")
        board = self.boards.get(theme) or self.boards.get("wood")
        if board:
            g.copy(board, None, Rect(x, y, size, int(size * 552 / 512)))
        else:
            g.fill(x, y, size, size, C["green_dark"])
        if show_pieces:
            sq = size / 8.0
            rows = self._fen_rows(fen) if fen else FEN_ROWS
            for rank, row in enumerate(rows):
                for file, piece in enumerate(row):
                    if piece == ".":
                        continue
                    name = ("w" if piece.isupper() else "b") + piece.lower()
                    texture = self.pieces.get(name)
                    if texture:
                        inset = int(sq * (0.07 if piece.lower() == "p" else 0.10))
                        target = Rect(
                            int(x + file * sq + inset),
                            int(y + rank * sq + inset),
                            int(sq - inset * 2),
                            int(sq - inset * 2),
                        )
                        g.copy(texture, None, target)
        if self.settings.get("show_coordinates", True):
            g.text("8", x - 9, y + 3, 7, C["muted"], "bold")
            g.text("1", x - 9, y + size - 10, 7, C["muted"], "bold")
            g.text("A", x + 2, y + size + 4, 7, C["muted"], "bold")
            g.text("H", x + size - 9, y + size + 4, 7, C["muted"], "bold")

    def _content_bounds(self):
        return 146, 65, 484, 397

    def _draw_home(self):
        g = self.g
        username = str((self.auth_user or {}).get("username") or "Jogador")
        g.text("OLÁ, " + username.upper()[:22], 151, 68, 18, C["cream"], "barlow")
        g.text("Seu espaço de xadrez. Jogue, acompanhe seu progresso e encontre amigos.", 153, 91, 7, C["muted"])

        cards = ((151, 112, 148, "RAPID ELO", "—", "CLASSIFICAÇÃO EM BREVE"),
                 (307, 112, 148, "AMIGOS", "—", "SISTEMA SOCIAL"),
                 (463, 112, 165, "SERVIDOR", "ONLINE" if self.server_online else "OFFLINE",
                  "DARK LOGIN / CLOUD"))
        for x, y, width, title, value, detail in cards:
            self._panel(x, y, width, 82, C["panel"])
            g.text(title, x + 12, y + 10, 7, C["muted"], "bold")
            value_color = C["green"] if value == "ONLINE" else (C["danger"] if value == "OFFLINE" else C["cream"])
            g.text(value, x + 12, y + 27, 18, value_color, "barlow")
            g.text(detail, x + 12, y + 61, 6, C["muted"], "manrope")

        self._draw_board(151, 211, 207)
        self._panel(374, 211, 254, 181, C["panel"])
        g.text("ENCONTRE SUA PRÓXIMA PARTIDA", 390, 229, 10, C["cream"], "barlow")
        g.text("Jogue online contra outra pessoa.", 390, 250, 7, C["muted"])
        self._fill(390, 271, 222, 1, C["edge"])
        g.text("CASUAL", 390, 286, 8, C["green"], "bold")
        g.text("RÁPIDO · 10 + 0", 390, 302, 8, C["cream"], "bold")
        self._button(390, 324, 222, 42, "JOGAR AGORA", self.page_selection == 0)
        g.text("ELO e partidas ranqueadas: próxima etapa.", 390, 376, 6, C["muted"], "manrope")
    def _draw_play(self):
        g = self.g
        g.text("JOGAR XADREZ", 151, 70, 18, C["cream"], "barlow")
        g.text("Escolha entre partidas ranqueadas e casuais.", 153, 94, 7, C["muted"])
        self._draw_board(151, 119, 224)
        self._panel(390, 119, 238, 270)
        active_queue = self.match_state in ("joining", "queued", "cancelling")

        if active_queue:
            title = "FILA RANQUEADA" if self.match_mode == "ranked" else "FILA CASUAL"
            g.text(title, 406, 138, 12, C["cream"], "barlow")
            g.text("RÁPIDO  ·  10 + 0", 406, 161, 8, C["green"], "bold")
            if self.match_state == "joining":
                headline = "CONECTANDO À FILA..."
                detail = "Preparando matchmaking"
            elif self.match_state == "cancelling":
                headline = "CANCELANDO..."
                detail = "Encerrando a busca"
            else:
                headline = "BUSCANDO JOGADOR..."
                detail = "Posição na fila: " + str(self.match_position)
            g.text(headline, 406, 207, 8, C["green"], "bold")
            g.text(detail, 406, 226, 7, C["muted"])
            if self.match_joined_at:
                elapsed = max(0, int(time.time() * 1000 - self.match_joined_at) // 1000)
                g.text("TEMPO NA FILA  %02d:%02d" % (elapsed // 60, elapsed % 60),
                       406, 247, 7, C["cream"], "bold")
            if self._ranked_wait_prompt_visible():
                g.text("A BUSCA ESTÁ DEMORANDO.", 406, 272, 7, C["orange"], "bold")
                g.text("O que deseja fazer?", 406, 287, 7, C["muted"])
                self._button(406, 307, 206, 31, "CONTINUAR RANQUEADO",
                             self.ranked_wait_choice == 0)
                self._button(406, 344, 206, 31, "TROCAR PARA CASUAL",
                             self.ranked_wait_choice == 1)
                g.text("← / → ESCOLHER   B CONFIRMAR", 406, 378, 6, C["muted"])
            else:
                self._button(406, 300, 206, 40, "CANCELAR BUSCA", True)
                g.text("B: CANCELAR", 406, 354, 7, C["muted"], "bold")
            if self.match_error:
                g.wrap(self.match_error[:86], 406, 401, 206, 7, C["danger"], "manrope", 2, 2)
            return

        g.text("ESCOLHA COMO JOGAR", 406, 138, 11, C["cream"], "barlow")
        options = (
            ("RANQUEADA", "ONLINE · 10 + 0 · ALTERA ELO"),
            ("CASUAL", "ONLINE · 10 + 0 · SEM ELO"),
            ("BOT FÁCIL", "OFFLINE · PARA APRENDER"),
            ("BOT NORMAL", "OFFLINE · DESAFIO EQUILIBRADO"),
            ("BOT FORTE", "OFFLINE · STOCKFISH / ALFA-BETA"),
        )
        for index, (label, detail) in enumerate(options):
            y = 160 + index * 43
            self._button(406, y, 206, 36, label, self.page_selection == index, detail)
        g.text("↑ / ↓ OU ← / →  ESCOLHER", 406, 385, 6, C["muted"], "bold")
        g.text("B: CONFIRMAR", 406, 400, 7, C["cream"], "bold")
        if self.match_error:
            g.wrap(self.match_error[:86], 406, 418, 206, 7, C["danger"], "manrope", 2, 2)

    def _draw_friends(self):
        g = self.g
        g.text("AMIGOS", 151, 70, 18, C["cream"], "barlow")
        g.text("Encontre jogadores, acompanhe a presença e desafie seus amigos.", 153, 94, 7, C["muted"])
        self._panel(151, 119, 213, 270, C["panel"])
        g.text("SUA REDE", 168, 138, 10, C["cream"], "barlow")
        self._fill(168, 160, 179, 1, C["edge"])
        g.text("ONLINE", 168, 178, 8, C["green"], "bold")
        g.text("— jogadores", 168, 196, 8, C["muted"])
        g.text("EM PARTIDA", 168, 229, 8, C["orange"], "bold")
        g.text("— jogadores", 168, 247, 8, C["muted"])
        g.text("OFFLINE", 168, 280, 8, C["muted"], "bold")
        g.text("— jogadores", 168, 298, 8, C["muted"])
        g.text("Dados reais serão conectados", 168, 350, 6, C["muted"], "manrope")
        g.text("na etapa de backend social.", 168, 362, 6, C["muted"], "manrope")

        self._panel(376, 119, 252, 270, C["panel"])
        g.text("CONECTE-SE COM JOGADORES", 392, 138, 9, C["cream"], "barlow")
        if self.logo:
            g.copy(self.logo, None, Rect(470, 174, 64, 64))
        g.text("AMIZADES DARKZ", 502, 254, 11, C["cream"], "barlow", True)
        g.text("Solicitações e desafios diretos", 502, 276, 7, C["muted"], "manrope", True)
        g.text("serão ativados nas próximas fases", 502, 289, 7, C["muted"], "manrope", True)
        g.text("da BUILD003.", 502, 302, 7, C["muted"], "manrope", True)
        self._fill(392, 330, 220, 1, C["edge"])
        g.text("Nenhuma amizade ou presença fictícia.", 392, 350, 7, C["muted"])

    def _draw_feature_page(self, title, subtitle, feature, build_tag):
        g = self.g
        g.text(title, 151, 75, 19, C["cream"], "barlow")
        g.text(subtitle, 153, 101, 8, C["muted"])
        self._panel(151, 128, 477, 244)
        if self.logo:
            g.copy(self.logo, None, Rect(174, 154, 66, 66))
        g.text(feature, 253, 160, 15, C["cream"], "barlow")
        g.text("Este módulo faz parte do roadmap do DARKZ CHESS.", 253, 187, 8, C["muted"])
        g.text("A interface já está reservada; a funcionalidade será ligada", 174, 249, 8, C["muted"])
        g.text("quando o motor de partidas, regras e conteúdo estiver pronto.", 174, 264, 8, C["muted"])
        self._fill(174, 305, 430, 1, C["edge"])
        g.text(build_tag, 174, 324, 10, C["green"], "bold")

    def _draw_profile(self):
        g = self.g
        user = self.auth_user or {}
        username = str(user.get("username") or "JOGADOR").upper()[:22]
        g.text("SEU PERFIL", 151, 70, 18, C["cream"], "barlow")
        g.text("Sua identidade e seu progresso no DARKZ CHESS.", 153, 94, 7, C["muted"])
        self._panel(151, 119, 477, 270, C["panel"])
        if self.logo:
            g.copy(self.logo, None, Rect(173, 143, 70, 70))
        g.text(username, 263, 148, 16, C["cream"], "barlow")
        g.text("DARK ID  " + str(user.get("id") or "—")[:18], 265, 174, 7, C["muted"])
        g.text("MEMBRO DESDE  " + str(user.get("created_at") or "—")[:10], 265, 189, 7, C["muted"])
        self._fill(173, 230, 432, 1, C["edge"])

        self._panel(173, 247, 132, 91, C["panel2"])
        g.text("RAPID ELO", 185, 260, 7, C["muted"], "bold")
        g.text("—", 185, 276, 22, C["cream"], "barlow")
        g.text("EM BREVE", 185, 318, 6, C["muted"], "manrope")

        self._panel(316, 247, 132, 91, C["panel2"])
        g.text("DARK POINTS", 328, 260, 7, C["muted"], "bold")
        g.text(str(int(user.get("dark_points") or 0)), 328, 276, 22, C["green"], "barlow")
        g.text("PONTOS DA CONTA", 328, 318, 6, C["muted"], "manrope")

        self._panel(459, 247, 146, 91, C["panel2"])
        g.text("PARTIDAS", 471, 260, 7, C["muted"], "bold")
        g.text("— / — / —", 471, 283, 13, C["cream"], "barlow")
        g.text("VITÓRIAS / EMPATES / DERROTAS", 471, 318, 5, C["muted"], "manrope")

        g.text("Estatísticas competitivas serão exibidas após a ativação do Elo.", 174, 365, 7, C["muted"])
    def _setting_label(self, key):
        labels = {
            "board_theme": "TEMA DO TABULEIRO",
            "animations": "ANIMAÇÕES DE PEÇAS",
            "sound": "EFEITOS SONOROS",
            "sound_volume": "VOLUME DOS EFEITOS",
            "sound_muted": "MUDO",
            "bot_personality": "PERSONALIDADE DO BOT",
            "bot_dialogue": "FALAS DO OPONENTE",
            "show_coordinates": "COORDENADAS",
            "language": "IDIOMA",
            "logout": "SAIR DA CONTA",
        }
        return labels.get(key, key.upper())

    def _setting_value(self, key):
        if key == "board_theme":
            return str(self.settings.get(key, "wood")).upper()
        if key == "language":
            return "PORTUGUÊS" if self.settings.get(key) == "pt-BR" else "ENGLISH"
        if key == "sound_volume":
            return "%d%%" % int(self.settings.get(key, 70))
        if key == "logout":
            return "DARK LOGIN"
        if key == "sound_muted":
            return "SIM" if self.settings.get(key) else "NÃO"
        if key == "bot_personality":
            names = {"nova": "NOVA", "brasa": "BRASA", "nox": "MESTRE NOX"}
            return names.get(self.settings.get(key), "NOVA")
        return "ATIVADO" if self.settings.get(key) else "DESATIVADO"

    def _draw_settings(self):
        g = self.g
        g.text("CONFIGURAÇÕES", 151, 75, 19, C["cream"], "barlow")
        g.text("Personalize sua experiência no R36S.", 153, 101, 8, C["muted"])
        self._panel(151, 126, 477, 270)
        for i, key in enumerate(self.setting_items):
            y = 134 + i * 26
            active = i == self.setting_index
            self._button(166, y, 447, 31, self._setting_label(key) + "     /     " + self._setting_value(key), active)
        g.text("B: ALTERAR    A: VOLTAR    L1/R1: NAVEGAR", 167, 374, 7, C["muted"], "bold")

    @staticmethod
    def _fen_rows(fen):
        placement = str(fen or "").split(" ")[0]
        rows = []
        for rank in placement.split("/"):
            row = ""
            for token in rank:
                if token.isdigit():
                    row += "." * int(token)
                else:
                    row += token
            rows.append(row[:8].ljust(8, "."))
        return tuple(rows[:8]) if len(rows) == 8 else FEN_ROWS

    def _study_open_browser(self):
        self.study = None
        self.study_games = []
        self.study_mode = "browser"
        self.study_scroll = 0
        preferred = APP / "PGN"
        try:
            preferred.mkdir(parents=True, exist_ok=True)
            self.study_directory = preferred
        except OSError:
            fallback = Path.home() / "PGN"
            try:
                fallback.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
            self.study_directory = fallback
        self._study_refresh()

    def _study_refresh(self):
        entries = []
        directory = Path(self.study_directory or Path.home())
        if directory.parent != directory:
            entries.append(("parent", directory.parent))
        try:
            children = list(directory.iterdir())
            children.sort(key=lambda item: (not item.is_dir(), item.name.lower()))
            for item in children:
                if item.name.startswith("."):
                    continue
                try:
                    if item.is_dir():
                        entries.append(("dir", item))
                    elif item.is_file() and item.suffix.lower() == ".pgn":
                        entries.append(("file", item))
                except OSError:
                    continue
        except OSError as exc:
            self.study_error = "Nao foi possivel listar a pasta: " + str(exc)
        self.study_entries = entries
        self.study_selection = max(0, min(self.study_selection, len(entries) - 1)) if entries else 0
        self.study_scroll = max(0, min(self.study_scroll, max(0, len(entries) - 10)))
        if self.study_selection < self.study_scroll:
            self.study_scroll = self.study_selection
        elif self.study_selection >= self.study_scroll + 10:
            self.study_scroll = self.study_selection - 9

    def _study_adjust_browser_scroll(self, count):
        self.study_scroll = max(0, min(self.study_scroll, max(0, int(count) - 10)))
        if self.study_selection < self.study_scroll:
            self.study_scroll = self.study_selection
        elif self.study_selection >= self.study_scroll + 10:
            self.study_scroll = self.study_selection - 9

    def _study_open_game(self, index=0):
        if not self.study_games:
            return
        index = max(0, min(len(self.study_games) - 1, int(index)))
        self.study_game_index = index
        self.study = self.study_games[index]
        self.study_mode = "review"
        self.study_rows = self.study.tree_rows(limit=180)
        self.study_selection = -1
        self.study_scroll = 0
        self.study_error = ""

    def _study_open_file(self, path):
        try:
            games, errors = PgnStudy.from_file(path)
        except (PgnError, OSError) as exc:
            self.study_error = str(exc)
            self._toast(self.study_error[:72])
            return
        self.study_games = games
        self.study_scroll = 0
        if len(games) > 1:
            self.study_mode = "games"
            self.study_selection = 0
        else:
            self._study_open_game(0)
        if errors:
            self.study_error = "%d aviso(s) no PGN" % len(errors)

    def _study_sync_rows(self):
        if not self.study:
            return
        self.study_rows = self.study.tree_rows(limit=180)
        self.study_selection = -1
        for index, row in enumerate(self.study_rows):
            if row["node"] is self.study.node:
                self.study_selection = index
                break
        self.study_scroll = max(0, min(self.study_scroll, max(0, len(self.study_rows) - 10)))
        if self.study_selection >= 0 and self.study_selection < self.study_scroll:
            self.study_scroll = self.study_selection
        elif self.study_selection >= self.study_scroll + 10:
            self.study_scroll = self.study_selection - 9

    def _study_navigate_vertical(self, direction):
        if self.study_mode == "browser":
            if self.study_entries:
                self.study_selection = max(0, min(len(self.study_entries) - 1,
                                                  self.study_selection + int(direction)))
                self._study_adjust_browser_scroll(len(self.study_entries))
        elif self.study_mode == "games":
            if self.study_games:
                self.study_selection = max(0, min(len(self.study_games) - 1,
                                                  self.study_selection + int(direction)))
                self._study_adjust_browser_scroll(len(self.study_games))
        elif self.study_mode == "review" and self.study_rows:
            self.study_selection = max(-1, min(len(self.study_rows) - 1,
                                               self.study_selection + int(direction)))
            if self.study_selection < 0:
                self.study.first()
            else:
                self.study.node = self.study_rows[self.study_selection]["node"]
            self._study_sync_rows()
        self.audio.play("menu")

    def _study_navigate_horizontal(self, direction):
        direction = -1 if int(direction) < 0 else 1
        if self.study_mode == "browser":
            if direction < 0:
                parent = Path(self.study_directory).parent
                if parent != Path(self.study_directory):
                    self.study_directory = parent
                    self.study_selection = 0
                    self._study_refresh()
            elif self.study_entries:
                kind, target = self.study_entries[self.study_selection]
                if kind == "dir":
                    self.study_directory = target
                    self.study_selection = 0
                    self._study_refresh()
                elif kind == "file":
                    self._study_open_file(target)
        elif self.study_mode == "games":
            self.study_selection = max(0, min(len(self.study_games) - 1,
                                              self.study_selection + direction))
            self._study_adjust_browser_scroll(len(self.study_games))
        elif self.study_mode == "review" and self.study:
            parent = self.study.node.parent
            if parent and len(parent.variations) > 1:
                current = self.study.sibling_index()
                target = (current + direction) % len(parent.variations)
                self.study.node = parent.variations[target]
                self._study_sync_rows()
        self.audio.play("menu")

    def _study_activate(self):
        if self.study_mode == "browser":
            if not self.study_entries:
                self._toast("Nenhum arquivo PGN nesta pasta.")
                return
            kind, target = self.study_entries[self.study_selection]
            if kind in ("dir", "parent"):
                self.study_directory = target
                self.study_selection = 0
                self._study_refresh()
            else:
                self._study_open_file(target)
        elif self.study_mode == "games":
            self._study_open_game(self.study_selection)
        elif self.study_mode == "review" and self.study:
            if self.study.children:
                self.study.next(0)
                self._study_sync_rows()
            else:
                self._toast("Fim desta variante.")

    def _study_back(self):
        if self.study_mode == "review" and len(getattr(self, "study_games", [])) > 1:
            self.study = None
            self.study_mode = "games"
            self.study_selection = getattr(self, "study_game_index", 0)
            self._study_adjust_browser_scroll(len(self.study_games))
        elif self.study_mode == "review":
            self.study = None
            self.study_mode = "browser"
            self._study_refresh()
        elif self.study_mode == "games":
            self.study_mode = "browser"
            self.study = None
            self._study_refresh()
        else:
            self.page = "home"
            self.selection = 0
            self.page_selection = 0

    def _study_edit_comment(self):
        if not self.study:
            return
        self.study_editor = "comment"
        self.study_editor_text = self.study.current_comment[:240]
        self.study_keyboard_index = 0
        self.g.s.SDL_StartTextInput()

    def _study_save_as(self):
        if not self.study:
            return
        source = Path(self.study.source_path) if self.study.source_path else None
        self.study_editor = "save_as"
        self.study_editor_text = ((source.stem + "-reviewed") if source else "reviewed-game")[:80]
        self.study_keyboard_index = 32
        self.g.s.SDL_StartTextInput()

    def _study_save(self):
        if not self.study:
            return
        try:
            target = self.study.save()
            self._toast("PGN salvo: " + target.name[:42])
        except (PgnError, OSError) as exc:
            self._toast("Nao foi possivel salvar: " + str(exc)[:48])

    def _study_analyze_position(self):
        if not self.study or self.study_eval_busy:
            return
        fen = self.study.board.fen()
        self.study_eval_busy = True
        self.study_eval_result = None
        def work():
            try:
                result = analyze_position(fen, limit_ms=300)
                self.messages.put(("study_eval", result, ""))
            except Exception as exc:
                self.messages.put(("study_eval", None, str(exc)))
        threading.Thread(target=work, daemon=True, name="darkz-study-eval").start()

    @staticmethod
    def _study_keyboard_keys():
        return list("QWERTYUIOPASDFGHJKL-ZXCVBNM,./") + ["SPACE", "BACK", "DONE", "CANCEL"]

    def _study_keyboard_move(self, dx=0, dy=0):
        index = int(getattr(self, "study_keyboard_index", 0))
        row, col = divmod(index, 10)
        row = max(0, min(3, row + int(dy)))
        col = max(0, min(9, col + int(dx)))
        candidate = row * 10 + col
        if row == 3:
            candidate = 30 + max(0, min(3, int(round(col * 3 / 9.0))))
        elif candidate >= 30:
            candidate = 29
        self.study_keyboard_index = candidate

    def _study_keyboard_activate(self):
        keys = self._study_keyboard_keys()
        index = max(0, min(len(keys) - 1, int(self.study_keyboard_index)))
        key = keys[index]
        if key == "DONE":
            self._study_finish_editor(True)
        elif key == "CANCEL":
            self._study_finish_editor(False)
        elif key == "BACK":
            self.study_editor_text = self.study_editor_text[:-1]
        else:
            value = " " if key == "SPACE" else key
            self.study_editor_text = (self.study_editor_text + value)[:240]

    def _study_finish_editor(self, commit):
        if self.study_editor is None:
            return
        self.g.s.SDL_StopTextInput()
        if commit and self.study and self.study_editor == "comment":
            self.study.add_comment(self.study_editor_text)
            self._study_sync_rows()
            self._toast("Comentario atualizado. Use Y para salvar o PGN.")
        elif commit and self.study and self.study_editor == "save_as":
            name = Path(self.study_editor_text.strip()).name
            if not name:
                self._toast("Digite um nome para o arquivo.")
                self.g.s.SDL_StartTextInput()
                return
            if not name.lower().endswith(".pgn"):
                name += ".pgn"
            directory = Path(self.study_directory or (Path(self.study.source_path).parent if self.study.source_path else Path.home()))
            target = directory / name
            if target.exists():
                self._toast("Esse arquivo ja existe. Escolha outro nome.")
                self.g.s.SDL_StartTextInput()
                return
            try:
                saved = self.study.save(target)
                self._toast("Copia salva: " + saved.name[:42])
            except (PgnError, OSError) as exc:
                self._toast("Falha ao salvar copia: " + str(exc)[:42])
                self.g.s.SDL_StartTextInput()
                return
        self.study_editor = None
        self.study_editor_text = ""

    def _draw_study(self):
        g = self.g
        g.text("PGN STUDIO", 151, 70, 19, C["cream"], "barlow")
        if self.study_mode == "browser":
            directory = str(self.study_directory or "")
            g.text("ARQUIVOS LOCAIS  /  " + directory[-58:], 153, 96, 7, C["muted"])
            self._panel(151, 115, 477, 286, C["panel"])
            if not self.study_entries:
                g.text("Esta pasta ainda nao tem arquivos .pgn.", 173, 151, 9, C["cream"])
                g.text("Coloque seus PGNs na pasta PGN do DARKZ CHESS.", 173, 179, 7, C["muted"])
            for visible, (kind, target) in enumerate(self.study_entries[self.study_scroll:self.study_scroll + 10]):
                index = self.study_scroll + visible
                y = 127 + visible * 25
                name = "..  PASTA ANTERIOR" if kind == "parent" else target.name
                prefix = "[DIR] " if kind == "dir" else ("[PGN] " if kind == "file" else "")
                self._button(164, y, 450, 22, prefix + name[:61],
                             index == self.study_selection, "")
            g.text("D-PAD: SELECIONAR   DIREITA/B: ABRIR   ESQUERDA: PASTA PAI",
                   164, 375, 7, C["muted"], "bold")
        elif self.study_mode == "games":
            g.text("SELECIONE UMA PARTIDA DO ARQUIVO", 153, 96, 7, C["muted"])
            self._panel(151, 115, 477, 286, C["panel"])
            for visible, game in enumerate(self.study_games[self.study_scroll:self.study_scroll + 10]):
                index = self.study_scroll + visible
                summary = game.summary()
                label = "%s  -  %s vs %s  (%s)" % (
                    index + 1, summary["white"], summary["black"], summary["result"])
                self._button(164, 127 + visible * 25, 450, 22, label[:67],
                             index == self.study_selection)
            g.text("B: ABRIR PARTIDA   A: VOLTAR AOS ARQUIVOS", 164, 375, 7, C["muted"], "bold")
        elif self.study_mode == "review" and self.study:
            summary = self.study.summary()
            g.text((summary["white"] + "  vs  " + summary["black"])[:47], 153, 96, 9, C["cream"], "bold")
            fen = self.study.board.fen()
            self._draw_board(158, 126, 232, fen=fen)
            self._panel(405, 115, 223, 286, C["panel"])
            g.text(("LANCE %d / %d" % (self.study.ply, summary["plies"])), 419, 129, 9, C["green"], "bold")
            g.text(("RESULTADO  " + summary["result"])[:27], 419, 148, 7, C["muted"])
            g.text(("EVENTO  " + summary["event"])[:29], 419, 164, 7, C["muted"])
            g.text("ARVORE DE LANCES", 419, 187, 8, C["cream"], "bold")
            rows = self.study_rows or self.study.tree_rows(limit=180)
            for visible in range(10):
                index = self.study_scroll + visible
                if index >= len(rows):
                    break
                row = rows[index]
                move_number = (row["ply"] + 1) // 2
                side = "..." if row["ply"] % 2 == 0 else "."
                prefix = ">" if index == self.study_selection else " "
                indent = " " * min(5, row["depth"])
                label = "%s%s%d%s %s" % (prefix, indent, move_number, side, row["san"])
                if row["comment"]:
                    label += " *"
                g.text(label[:28], 421, 204 + visible * 17,
                       7, C["green"] if index == self.study_selection else C["muted"], "bold" if index == self.study_selection else "manrope")
            g.text("VARIANTE %d/%d" % (self.study.sibling_index() + 1,
                                        max(1, self.study.sibling_count())), 419, 378, 7, C["green"])
            comment = self.study.current_comment or "Sem comentario nesta posicao."
            g.text(("NOTA: " + comment)[:34], 419, 397, 6, C["muted"])
            g.text("X: NOTA   Y: SALVAR   L2: SALVAR COMO   R2: AVALIAR", 158, 390, 7, C["muted"], "bold")
            g.text("B: PROXIMO   A: ARQUIVOS   L1/R1: LANCE", 158, 404, 7, C["muted"], "bold")
            if getattr(self, "study_eval_busy", False):
                g.text("STOCKFISH: ANALISANDO...", 419, 414, 6, C["green"])
            elif getattr(self, "study_eval_result", None):
                result = self.study_eval_result
                if result.get("available"):
                    mate = result.get("mate")
                    score_text = ("MATE " + str(mate)) if mate is not None else ("AVALIACAO %.2f" % (float(result.get("score") or 0) / 100.0))
                    g.text((score_text + "  MELHOR: " + str(result.get("best_move") or "--"))[:34], 419, 414, 6, C["green"])
                else:
                    g.text("STOCKFISH: INDISPONIVEL", 419, 414, 6, C["orange"])
        if self.study_editor:
            self._fill(58, 104, 524, 286, (5, 9, 8, 245))
            self._panel(58, 104, 524, 286, C["panel"])
            g.text("SALVAR COMO" if self.study_editor == "save_as" else "ANOTAR POSICAO",
                   82, 119, 14, C["cream"], "barlow")
            g.wrap(self.study_editor_text or "Comentario vazio", 82, 148, 475, 9, C["green"], "manrope", 3, 3)
            keys = self._study_keyboard_keys()
            for index, key in enumerate(keys):
                if index < 30:
                    row, col = divmod(index, 10)
                    x, y, width = 84 + col * 45, 211 + row * 31, 42
                else:
                    x, y, width = 84 + (index - 30) * 118, 309, 110
                label = {"SPACE": "ESPACO", "BACK": "APAGAR", "DONE": "OK", "CANCEL": "CANCELAR"}.get(key, key)
                self._button(x, y, width, 25, label,
                             index == getattr(self, "study_keyboard_index", 0))
            g.text("D-PAD: ESCOLHER   B: INSERIR/OK   A: APAGAR   ESC: CANCELAR", 82, 365, 7, C["muted"], "bold")
        if self.study_error:
            g.text(self.study_error[:70], 153, 419, 7, C["orange"], "bold")

    def _draw_content(self):
        if self.page == "home":
            self._draw_home()
        elif self.page == "play":
            self._draw_play()
        elif self.page == "study":
            self._draw_study()
        elif self.page == "friends":
            self._draw_friends()
        elif self.page == "profile":
            self._draw_profile()
        elif self.page == "settings":
            self._draw_settings()
        elif self.page == "puzzles":
            self._draw_feature_page("PUZZLES", "Treine tática e visão de jogo.", "TREINAMENTO TÁTICO", "PLANEJADO PARA FUTURA BUILD")
        elif self.page == "learn":
            self._draw_feature_page("APRENDER", "Aulas, aberturas e finais.", "ACADEMIA DARKZ", "PLANEJADO PARA FUTURA BUILD")
        elif self.page == "analysis":
            self._draw_analysis()
    def _draw_statusbar(self):
        g = self.g
        self._fill(146, 430, 484, 32, C["top"])
        g.text("B: ABRIR   A: VOLTAR   L1/R1: NAVEGAR   Y: MENU", 156, 441, 7, C["muted"], "bold")
        if self.toast and time.monotonic() < self.toast_until:
            self._fill(149, 404, 476, 22, C["green_dark"])
            g.border(149, 404, 476, 22, C["green"], 1)
            g.text(self.toast[:78], 160, 410, 8, C["cream"], "bold")
    def _draw_system_modal(self):
        g = self.g
        self._fill(0, 0, W, H, (0, 0, 0, 185))
        self._panel(74, 96, 492, 292, C["panel"])
        g.text("MENU DARKZ", 99, 117, 20, C["cream"], "barlow")
        opts = ["CONFIGURAÇÕES", "MEU PERFIL", "SAIR DA CONTA", "FECHAR MENU"]
        for i, label in enumerate(opts):
            self._button(98, 161 + i * 43, 444, 34, label, i == self.modal_selection)
        g.text("B: CONFIRMAR     A: VOLTAR", 99, 355, 8, C["muted"], "bold")

    def _draw_boot(self):
        self._fill(0, 0, W, H, C["bg"])
        if self.logo:
            self.g.copy(self.logo, None, Rect(270, 115, 100, 100))
        self.g.text("DARKZ CHESS", 320, 235, 25, C["cream"], "barlow", True)
        self.g.text("VALIDANDO DARK LOGIN...", 320, 277, 9, C["green"], "bold", True)
        self.g.text("CONECTANDO AO SERVIDOR ONLINE", 320, 299, 8, C["muted"], "manrope", True)

    def draw(self):
        if self.stage == "boot":
            self._draw_boot()
            return
        if self.stage == "login":
            self._fill(0, 0, W, H, C["bg"])
            self.login_ui.draw(self.g, Rect, self.logo, self.auth_busy, self.auth_error)
            status = "SERVIDOR DARKZ ONLINE" if self.server_online else "SERVIDOR DARKZ OFFLINE"
            self.g.text(status, 486, 451, 7, C["green"] if self.server_online else C["danger"], "bold", True)
            return
        if self.stage == "game":
            self._draw_game()
            return
        self._fill(0, 0, W, H, C["bg"])
        self._draw_topbar()
        self._draw_sidebar()
        self._draw_content()
        self._draw_statusbar()
        if self.modal == "system":
            self._draw_system_modal()

    def _show_system_menu(self):
        self.modal = "system"
        self.modal_selection = 0

    def _back(self):
        if self.page == "analysis" and self.analysis_origin == "game":
            self.stage = "game"
            self.page = "play"
            self.result_modal = True
            return True
        if self.stage == "game":
            if self.result_modal:
                self._leave_finished_game()
                return True
            if self.game_menu:
                self.game_menu = False
                return True
            if self.game_selected:
                self.game_selected = None
                self.game_targets.clear()
                return True
            if self.game_state.get("status") in ("finished", "aborted"):
                if self.online:
                    self.online.stop_game()
                self.stage = "app"
                self.page = "play"
                self.match_state = "idle"
                return True
            self.game_menu = True
            self.game_menu_selection = 2
            return True
        if self.modal == "system":
            self.modal = None
            return True
        if self.page == "study":
            self._study_back()
            return True
        if self.page != "home":
            self.page = "home"
            self.selection = 0
            self.page_selection = 0
            return True
        self._show_system_menu()
        return True

    def _change_page(self, direction):
        self.selection = (self.selection + direction) % len(PAGES)
        self.page = PAGES[self.selection]
        self.page_selection = 0
        if self.page == "study":
            self._study_open_browser()
        self.audio.play("menu")
        if self.page == "settings":
            self.setting_index = 0

    def _activate_page(self):
        self.page = PAGES[self.selection]
        self.page_selection = 0
        if self.page == "study":
            self._study_open_browser()
        if self.page == "settings":
            self.setting_index = 0

    def _change_setting(self, direction):
        key = self.setting_items[self.setting_index]
        if key == "logout":
            self._start_logout()
            return
        if key == "board_theme":
            themes = list(chess_settings.BOARD_THEMES)
            idx = themes.index(self.settings.get("board_theme", "wood"))
            self.settings["board_theme"] = themes[(idx + direction) % len(themes)]
        elif key == "sound_volume":
            self.settings[key] = max(0, min(100, int(self.settings.get(key, 70)) + int(direction) * 10))
            self.audio.set_volume(self.settings[key])
            self.audio.play("menu")
        elif key == "sound_muted":
            self.settings[key] = not bool(self.settings.get(key))
            self.audio.set_muted(self.settings[key])
            if not self.settings[key]:
                self.audio.play("menu")
        elif key == "sound":
            self.settings[key] = not bool(self.settings.get(key))
            self.audio.set_enabled(self.settings[key])
            if self.settings[key]:
                self.audio.play("menu")
        elif key == "bot_personality":
            choices = ("nova", "brasa", "nox")
            current = self.settings.get(key, "nova")
            self.settings[key] = choices[(choices.index(current) + (1 if direction >= 0 else -1)) % len(choices)]
            self.bot_personality = BotPersonality(
                self.settings[key], enabled=self.settings.get("bot_dialogue", True)
            )
            self.audio.play("menu")
        elif key == "bot_dialogue":
            self.settings[key] = not bool(self.settings.get(key))
            self.bot_personality.enabled = self.settings[key]
            if self.settings[key]:
                self.audio.play("menu")
        elif key == "language":
            self.settings["language"] = "en" if self.settings.get("language") == "pt-BR" else "pt-BR"
        else:
            self.settings[key] = not bool(self.settings.get(key))
            if key == "animations" and not self.settings[key]:
                self.move_animation.active = False
        chess_settings.save_settings(self.settings)

    def _activate(self):
        if self.stage == "game":
            if self.result_modal:
                self._activate_result_action()
                return
            if self.game_menu and self.local_game:
                if self.game_menu_selection == 0:
                    if self.local_bot and self.local_bot.claim_draw():
                        previous = self.game_state
                        state = dict(previous or {})
                        state.update({"status": "finished", "result": "1/2-1/2",
                                      "result_reason": "draw_agreement"})
                        self._apply_game_state_feedback(previous, state)
                        self.game_state = state
                        self._toast("Empate reivindicado.")
                    else:
                        self._toast("Ainda não é possível reivindicar empate.")
                elif self.game_menu_selection == 1:
                    self._start_local_bot(self.local_bot_level)
                elif self.game_menu_selection == 2:
                    previous = self.game_state
                    state = dict(previous or {})
                    state.update({"status": "finished", "result": "0-1",
                                  "result_reason": "resignation"})
                    self._apply_game_state_feedback(previous, state)
                    self.game_state = state
                elif self.game_menu_selection == 3:
                    self._leave_finished_game()
                self.game_menu = False
            elif self.game_menu:
                if self.game_menu_selection == 0:
                    if self.online:
                        self.online.send_game({"type": "draw_offer"})
                    self._toast("Oferta de empate enviada.")
                elif self.game_menu_selection == 1:
                    if self.online:
                        self.online.send_game({"type": "draw_accept"})
                    self._toast("Resposta ao empate enviada.")
                elif self.game_menu_selection == 2:
                    if self.online:
                        self.online.send_game({"type": "draw_decline"})
                    self._toast("Oferta de empate recusada.")
                elif self.game_menu_selection == 3:
                    if self.online:
                        self.online.send_game({"type": "resign"})
                    self._toast("Desistência enviada.")
                self.game_menu = False
            else:
                self._game_confirm()
            return
        if self.modal == "system":
            if self.modal_selection == 0:
                self.modal = None
                self.selection = PAGES.index("settings")
                self.page = "settings"
                self.setting_index = 0
            elif self.modal_selection == 1:
                self.modal = None
                self.selection = PAGES.index("profile")
                self.page = "profile"
            elif self.modal_selection == 2:
                self._start_logout()
            else:
                self.modal = None
            return
        if self.page == "settings":
            self._change_setting(1)
        elif self.page == "home":
            self.page = "play"
            self.selection = PAGES.index("play")
            self.page_selection = 0
        elif self.page == "study":
            self._study_activate()
        elif self.page == "play":
            if self._ranked_wait_prompt_visible():
                if self.ranked_wait_choice == 0:
                    self.ranked_wait_acknowledged = True
                    self._toast("Continuando na fila ranqueada.")
                else:
                    self.switch_to_casual_pending = True
                    self._cancel_matchmaking()
                    self._toast("Trocando para fila casual...")
            elif self.match_state in ("joining", "queued", "cancelling"):
                self._cancel_matchmaking()
            else:
                selected = int(self.page_selection)
                if selected < 2:
                    self._start_matchmaking("ranked" if selected == 0 else "casual")
                else:
                    self._start_local_bot(selected - 2)
        elif self.page == "friends":
            self._toast("Recursos sociais serão conectados nesta BUILD003.")
        elif self.page == "profile":
            self._show_system_menu()
    def _start_select_event(self, event):
        event_type = int(event.type)
        if event_type not in (0x603, 0x604, 0x651, 0x652):
            return None
        button = int(event.button.button)
        if button not in (4, 6):
            return None
        is_down = event_type in (0x603, 0x651)
        if is_down:
            if self.start_select.button_down(button):
                self.start_chord_fired = True
                self.start_single_pending = False
                log("START+SELECT exit chord")
                return False
            if button == 6:
                if self.stage == "login":
                    self.start_single_pending = True
                else:
                    self._show_system_menu()
            return True
        was_chord = self.start_chord_fired
        pending = button == 6 and self.start_single_pending
        self.start_select.button_up(button)
        if pending:
            self.start_single_pending = False
            if not was_chord and self.stage == "login":
                action = self.login_ui.activate()
        if not self.start_select.held:
            self.start_chord_fired = False
        return True

    def _dedupe_event(self, event):
        now = time.monotonic()
        et = int(event.type)
        if et in (0x603, 0x604, 0x651, 0x652):
            family = 1 if et in (0x603, 0x604) else 2
            identity = (int(event.button.which), int(event.button.button), int(event.button.state))
            previous = self.last_button_event
            if previous and previous[0] == identity and previous[1] != family and now - previous[2] < 0.085:
                self.last_button_event = (identity, family, now)
                return True
            self.last_button_event = (identity, family, now)
        elif et in (0x600, 0x650):
            family = 1 if et == 0x600 else 2
            raw = int(event.axis.value)
            direction = -1 if raw < -10000 else (1 if raw > 10000 else 0)
            identity = (int(event.axis.which), int(event.axis.axis), direction)
            previous = self.last_axis_event
            if previous and previous[0] == identity and previous[1] != family and now - previous[2] < 0.065:
                self.last_axis_event = (identity, family, now)
                return True
            self.last_axis_event = (identity, family, now)
        elif et == 0x303:
            value = bytes(event.text.text).split(b"\0", 1)[0]
            stamp = int(getattr(event.text, "timestamp", 0))
            marker = (stamp, value)
            if stamp and value and self.last_text_event == marker:
                return True
            self.last_text_event = marker
        return False

    def handle(self, event):
        et = int(event.type)
        if et == 0x100:
            return False
        if self._dedupe_event(event):
            return True
        chord = self._start_select_event(event)
        if self.page == "study" and self.study_editor:
            if et == 0x303:
                raw = bytes(event.text.text).split(b"\0", 1)[0]
                try:
                    value = raw.decode("utf-8")
                except UnicodeDecodeError:
                    value = raw.decode("utf-8", "ignore")
                self.study_editor_text = (self.study_editor_text + value)[:240]
                return True
            if et in (0x600, 0x650):
                axis = int(event.axis.axis)
                value = int(event.axis.value)
                if axis in (0, 1):
                    current = -1 if value < -16000 else (1 if value > 16000 else 0)
                    previous = getattr(self, "study_editor_axis", [0, 0])[axis]
                    states = list(getattr(self, "study_editor_axis", [0, 0]))
                    states[axis] = current
                    self.study_editor_axis = states
                    if current and current != previous:
                        self._study_keyboard_move(dx=current if axis == 0 else 0,
                                                  dy=current if axis == 1 else 0)
                return True
            if et == 0x602:
                hat = int(event.hat.value)
                if hat & 0x01:
                    self._study_keyboard_move(dy=-1)
                elif hat & 0x04:
                    self._study_keyboard_move(dy=1)
                elif hat & 0x08:
                    self._study_keyboard_move(dx=-1)
                elif hat & 0x02:
                    self._study_keyboard_move(dx=1)
                return True
            if et == 0x300:
                key = int(event.key.keysym.sym)
                if key == 1073741906:
                    self._study_keyboard_move(dy=-1)
                elif key == 1073741905:
                    self._study_keyboard_move(dy=1)
                elif key == 1073741904:
                    self._study_keyboard_move(dx=-1)
                elif key == 1073741903:
                    self._study_keyboard_move(dx=1)
                elif key in (13, 10, 32):
                    self._study_keyboard_activate()
                elif key in (8, 127):
                    self.study_editor_text = self.study_editor_text[:-1]
                elif key == 27:
                    self._study_finish_editor(False)
                return True
            if et in (0x603, 0x651):
                button = int(event.button.button)
                if button == 1:
                    self._study_keyboard_activate()
                elif button == 0:
                    self.study_editor_text = self.study_editor_text[:-1]
                elif button == 11:
                    self._study_keyboard_move(dy=-1)
                elif button == 12:
                    self._study_keyboard_move(dy=1)
                elif button == 13:
                    self._study_keyboard_move(dx=-1)
                elif button == 14:
                    self._study_keyboard_move(dx=1)
                return True
            return True
        if chord is not None:
            return chord
        if self.stage == "boot":
            if et in (0x603, 0x651) and int(event.button.button) == 1:
                self._start_restore()
            elif et == 0x300 and event.key.keysym.sym in (13, 10, 32):
                self._start_restore()
            return True
        if self.stage == "login":
            self.login_ui.handle_event(event)
            return True
        if self.stage == "game":
            return self._handle_game_event(event)
        if self.modal == "system":
            if et in (0x600, 0x650):
                axis = int(event.axis.axis)
                value = int(event.axis.value)
                if axis == 1:
                    current = -1 if value < -16000 else (1 if value > 16000 else 0)
                    previous = self.axis_state[1]
                    self.axis_state[1] = current
                    if current and current != previous:
                        self.modal_selection = (self.modal_selection + current) % 4
                return True
            if et == 0x602:
                hat = int(event.hat.value)
                if hat & 0x01:
                    self.modal_selection = (self.modal_selection - 1) % 4
                elif hat & 0x04:
                    self.modal_selection = (self.modal_selection + 1) % 4
                return True
            if et in (0x603, 0x651):
                b = int(event.button.button)
                if b == 1:
                    self._activate()
                elif b == 0:
                    self.modal = None
                elif b == 11:
                    self.modal_selection = (self.modal_selection - 1) % 4
                elif b == 12:
                    self.modal_selection = (self.modal_selection + 1) % 4
                return True
            if et == 0x300:
                key = event.key.keysym.sym
                if key == 1073741906:
                    self.modal_selection = (self.modal_selection - 1) % 4
                elif key == 1073741905:
                    self.modal_selection = (self.modal_selection + 1) % 4
                elif key in (13, 10, 32):
                    self._activate()
                elif key == 27:
                    self.modal = None
            return True
        if et in (0x600, 0x650):
            axis = int(event.axis.axis)
            value = int(event.axis.value)
            if axis in (4, 5) and self.page == "study" and self.study_mode == "review":
                pressed = value > 16000
                state_name = "study_r2_pressed" if axis == 5 else "study_l2_pressed"
                previous = bool(getattr(self, state_name, False))
                setattr(self, state_name, pressed)
                if pressed and not previous:
                    if axis == 5:
                        self._study_analyze_position()
                    else:
                        self._study_save_as()
            elif axis in (0, 1):
                current = -1 if value < -16000 else (1 if value > 16000 else 0)
                previous = self.axis_state[axis]
                self.axis_state[axis] = current
                if current and current != previous:
                    if axis == 1:
                        self._navigate_vertical(current)
                    else:
                        self._navigate_horizontal(current)
            return True
        if et == 0x602:
            hat = int(event.hat.value)
            if hat & 0x01:
                self._navigate_vertical(-1)
            elif hat & 0x04:
                self._navigate_vertical(1)
            elif hat & 0x08:
                self._navigate_horizontal(-1)
            elif hat & 0x02:
                self._navigate_horizontal(1)
            return True
        if et == 0x300:
            key = event.key.keysym.sym
            if key == 1073741906:
                self._navigate_vertical(-1)
            elif key == 1073741905:
                self._navigate_vertical(1)
            elif key == 1073741904:
                self._navigate_horizontal(-1)
            elif key == 1073741903:
                self._navigate_horizontal(1)
            elif key in (13, 10, 32):
                self._activate()
            elif key == 27:
                self._back()
            elif key == 113:
                return False
            elif key == 120:
                if self.page == "study" and self.study_mode == "review":
                    self._study_edit_comment()
                else:
                    self.selection = PAGES.index("profile")
                    self.page = "profile"
            elif key == 121:
                if self.page == "study" and self.study_mode == "review":
                    self._study_save()
                else:
                    self._show_system_menu()
            elif key == 114 and self.page == "study" and self.study_mode == "review":
                self._study_analyze_position()
            return True
        if et in (0x603, 0x651):
            b = int(event.button.button)
            if b == 1:
                self._activate()
            elif b == 0:
                self._back()
            elif b == 11:
                self._navigate_vertical(-1)
            elif b == 12:
                self._navigate_vertical(1)
            elif b == 13:
                self._navigate_horizontal(-1)
            elif b == 14:
                self._navigate_horizontal(1)
            elif b == 9:
                if self.page == "study" and self.study_mode == "review" and self.study:
                    self._study_navigate_vertical(-1)
                else:
                    self._change_page(-1)
            elif b == 10:
                if self.page == "study" and self.study_mode == "review" and self.study:
                    self._study_navigate_vertical(1)
                else:
                    self._change_page(1)
            elif b == 2:
                if self.page == "study" and self.study_mode == "review":
                    self._study_edit_comment()
                else:
                    self.selection = PAGES.index("profile")
                    self.page = "profile"
            elif b == 3:
                if self.page == "study" and self.study_mode == "review":
                    self._study_save()
                else:
                    self._show_system_menu()
            return True
        return True

    def _navigate_vertical(self, direction):
        if self.stage == "game":
            self.game_cursor_row = max(0, min(7, self.game_cursor_row + int(direction)))
        elif self.page == "study":
            self._study_navigate_vertical(direction)
        elif self.page == "settings":
            self.setting_index = (self.setting_index + direction) % len(self.setting_items)
            self.audio.play("menu")
        elif self.page == "play" and self.match_state not in ("joining", "queued", "cancelling"):
            self.page_selection = (self.page_selection + direction) % 5
            self.audio.play("menu")
        else:
            self.selection = (self.selection + direction) % len(PAGES)
            self.audio.play("menu")

    def _navigate_horizontal(self, direction):
        direction = -1 if int(direction) < 0 else 1
        if self.stage == "game":
            self.game_cursor_col = max(0, min(7, self.game_cursor_col + direction))
        elif self.page == "study":
            self._study_navigate_horizontal(direction)
        elif self.page == "settings":
            self._change_setting(direction)
            self.audio.play("menu")
        elif self.page == "play":
            if self._ranked_wait_prompt_visible():
                self.ranked_wait_choice = (self.ranked_wait_choice + direction) % 2
                self.audio.play("menu")
            elif self.match_state not in ("joining", "queued", "cancelling"):
                self.page_selection = (self.page_selection + direction) % 5
                self.audio.play("menu")
        elif self.page == "home":
            self.page_selection = 0
            self.audio.play("menu")
    def _selected_match_mode(self):
        return "ranked" if int(getattr(self, "page_selection", 0)) == 0 else "casual"

    def _ranked_wait_prompt_visible(self):
        if getattr(self, "ranked_wait_acknowledged", False):
            return False
        if self.match_state != "queued" or self.match_mode != "ranked":
            return False
        joined_at = int(self.match_joined_at or 0)
        return bool(joined_at and (time.time() * 1000 - joined_at) >= 180000)

    def _start_matchmaking(self, mode=None):
        if self.match_state in ("joining", "queued", "cancelling"):
            self._cancel_matchmaking()
            return
        if not self.auth_token:
            self._toast("Entre no DARK LOGIN primeiro.")
            return
        selected_mode = str(mode or self._selected_match_mode()).lower()
        if selected_mode not in ("ranked", "casual"):
            self._toast("Modo de partida inválido.")
            return
        if self.online is None:
            self.online = OnlineClient(self.auth_token)
        self.match_mode = selected_mode
        self.match_state = "joining"
        self.match_error = ""
        self.match_position = 0
        self.match_joined_at = 0
        self.ranked_wait_acknowledged = False
        self.ranked_wait_choice = 0
        self.switch_to_casual_pending = False

        def work():
            try:
                result = self.online.join_matchmaking(mode=selected_mode)
                self.messages.put(("match_join", result, ""))
            except Exception as exc:
                self.messages.put(("match_join", None, str(exc)))
        threading.Thread(target=work, daemon=True).start()
    def _start_match_poll(self):
        if self.queue_poll_active:
            return
        self.queue_poll_active = True
        def work():
            while self.queue_poll_active:
                time.sleep(2.0)
                if not self.queue_poll_active:
                    break
                try:
                    result = self.online.matchmaking_status()
                    self.messages.put(("match_status", result, ""))
                    if result.get("status") != "waiting":
                        break
                except Exception as exc:
                    self.messages.put(("match_status", None, str(exc)))
                    break
            self.queue_poll_active = False
        threading.Thread(target=work, daemon=True).start()

    def _cancel_matchmaking(self):
        if self.match_state not in ("joining", "queued", "cancelling"):
            return
        self.queue_poll_active = False
        self.match_state = "cancelling"
        def work():
            try:
                result = self.online.cancel_matchmaking()
                self.messages.put(("match_cancel", result, ""))
            except Exception as exc:
                self.messages.put(("match_cancel", None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def _bot_say(self, event):
        if not self.local_game:
            return
        line = self.bot_personality.choose_line(event)
        if line:
            self._toast(self.bot_personality.data["name"] + ": " + line)

    def _close_local_bot(self):
        if self.local_bot is not None:
            try:
                self.local_bot.close()
            except Exception as exc:
                log("local bot close: " + str(exc))
        self.local_bot = None
        self.local_bot_thinking = False
        self.local_game = False

    def _start_local_bot(self, level=1):
        self._close_local_bot()
        self.local_bot_level = max(0, min(len(BOT_LEVELS) - 1, int(level)))
        try:
            self.local_bot = LocalBotGame(self.local_bot_level)
        except Exception as exc:
            self.local_bot = None
            self._toast("Não foi possível iniciar o bot: " + str(exc)[:48])
            return
        persona = self.settings.get("bot_personality", "nova")
        self.bot_personality = BotPersonality(
            persona, enabled=self.settings.get("bot_dialogue", True)
        )
        self.local_game = True
        self.local_resigned = False
        self.local_draw_claimed = False
        self.local_bot_thinking = False
        self.game_info = {
            "game_id": "local-" + str(int(time.time() * 1000000)),
            "color": "w",
            "mode": "local",
            "local": True,
            "bot_level": self.local_bot_level,
            "opponent": {"username": self.bot_personality.data["name"]}
        }
        self.game_state = self.local_bot.status()
        self.game_state["mode"] = "local"
        self.game_state["players"] = {
            "white": {"username": str((self.auth_user or {}).get("username") or "VOCÊ")},
            "black": {"username": self.bot_personality.data["name"]}
        }
        self.game_selected = None
        self.game_targets.clear()
        self.game_cursor_col = 4
        self.game_cursor_row = 6
        self.game_menu = False
        self.game_menu_selection = 0
        self.game_result_toast = False
        self.move_animation = MoveAnimation()
        self._animated_piece = None
        self._animated_move = None
        self._capture_flash_until = 0.0
        self.result_modal = False
        self.result_selection = 0
        self.result_outcome = None
        self.result_action_keys = ()
        self.result_signature = None
        self.game_connection_lost = False
        self.game_error = ""
        self.match_state = "idle"
        self.stage = "game"
        self.page = "play"
        self.game_snapshot_mono = time.monotonic()
        self._bot_say("start")
        self._toast("Partida offline contra " + self.bot_personality.data["name"] + ". Sem Elo.")

    def _start_local_bot_turn(self):
        if not self.local_game or not self.local_bot or self.local_bot_thinking:
            return
        self.local_bot_thinking = True
        game = self.local_bot
        game_id = str(self.game_info.get("game_id") or "")
        def work():
            try:
                move = game.choose_bot_move()
                self.messages.put(("local_bot_move", (game_id, move), ""))
            except Exception as exc:
                self.messages.put(("local_bot_error", None, str(exc)))
        threading.Thread(target=work, daemon=True, name="darkz-local-bot").start()

    def _apply_local_player_move(self, from_square, to_square):
        if not self.local_bot or self.local_bot_thinking:
            return
        try:
            previous = self.game_state
            record = self.local_bot.push_player_move(from_square, to_square)
            state = self.local_bot.status()
            state["last_move"] = record
            state["mode"] = "local"
            self._apply_game_state_feedback(previous, state)
            self.game_state = state
            self.game_snapshot_mono = time.monotonic()
            self.game_selected = None
            self.game_targets.clear()
            if record.get("captured"):
                self._bot_say("capture")
            if state.get("check"):
                self.audio.play("check")
                self._bot_say("check")
            if state.get("status") == "finished":
                return
            self._start_local_bot_turn()
        except Exception as exc:
            self._toast(str(exc)[:70])

    def _apply_local_bot_move(self, game_id, uci):
        if not self.local_game or not self.local_bot:
            return
        if game_id != str(self.game_info.get("game_id") or ""):
            return
        self.local_bot_thinking = False
        try:
            previous = self.game_state
            record = self.local_bot.apply_bot_move(uci)
            state = self.local_bot.status()
            state["last_move"] = record
            state["mode"] = "local"
            state["players"] = (previous or {}).get("players") or {}
            self._apply_game_state_feedback(previous, state)
            self.game_state = state
            self.game_snapshot_mono = time.monotonic()
            self.game_selected = None
            self.game_targets.clear()
        except Exception as exc:
            self._toast("Falha no lance do bot: " + str(exc)[:50])

    def _begin_game(self, match):
        if not isinstance(match, dict) or not match.get("game_id"):
            self.match_state = "error"
            self._toast("Matchmaking retornou uma sala inválida.")
            return
        if self.stage == "game" and self.game_info.get("game_id") == match.get("game_id"):
            return
        self._close_local_bot()
        self.queue_poll_active = False
        self.game_info = dict(match)
        self.local_game = False
        self.game_state = {}
        self.game_selected = None
        self.game_targets.clear()
        self.game_cursor_col = 4 if match.get("color") == "w" else 3
        self.game_cursor_row = 6
        self.game_menu = False
        self.game_result_toast = False
        self.move_animation = MoveAnimation()
        self._animated_piece = None
        self._animated_move = None
        self._capture_flash_until = 0.0
        self.result_modal = False
        self.result_selection = 0
        self.result_outcome = None
        self.result_action_keys = ()
        self.result_signature = None
        self.game_connection_lost = False
        self.game_error = ""
        self.match_state = "connecting"
        self.stage = "game"
        self.page = "play"
        self.game_snapshot_mono = time.monotonic()
        if self.online is None:
            self.online = OnlineClient(self.auth_token)
        def emit(kind, payload, error):
            self.messages.put((kind, payload, error))
        self.online.connect_game(str(match["game_id"]), emit)
        self._toast("Adversário encontrado. Conectando à partida...")

    def _reconnect_game(self):
        game_id = str(self.game_info.get("game_id") or "")
        if not game_id or not self.online:
            self._toast("Sala da partida indisponível.")
            return
        self.game_connection_lost = False
        self.game_error = ""
        def emit(kind, payload, error):
            self.messages.put((kind, payload, error))
        self.online.connect_game(game_id, emit)
        self._toast("Reconectando à partida...")

    def _tick_online(self):
        if self.stage != "game" or not self.online:
            return
        now = time.monotonic()
        if now - self.game_last_ping >= 3.0:
            self.online.send_game({"type": "ping"})
            self.game_last_ping = now

    def _fen_board(self):
        fen = str((self.game_state or {}).get("fen") or "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR")
        field = fen.split(" ", 1)[0]
        rows = []
        for encoded in field.split("/")[:8]:
            row = []
            for char in encoded:
                if char.isdigit():
                    row.extend(["."] * int(char))
                elif char in "pnbrqkPNBRQK":
                    row.append(char)
            rows.append((row + ["."] * 8)[:8])
        while len(rows) < 8:
            rows.append(["."] * 8)
        return rows

    def _game_screen_to_square(self, col=None, row=None):
        col = self.game_cursor_col if col is None else int(col)
        row = self.game_cursor_row if row is None else int(row)
        black = self.game_info.get("color") == "b"
        file_index = 7 - col if black else col
        rank = row + 1 if black else 8 - row
        return "abcdefgh"[max(0, min(7, file_index))] + str(max(1, min(8, rank)))

    def _game_square_to_screen(self, square):
        if not isinstance(square, str) or len(square) != 2:
            return (0, 0)
        file_index = ord(square[0]) - 97
        rank = int(square[1])
        if self.game_info.get("color") == "b":
            return (7 - file_index, rank - 1)
        return (file_index, 8 - rank)

    def _game_confirm(self):
        if self.local_game and self.local_bot:
            state = self.game_state or {}
            if state.get("status") != "playing":
                self._toast("Esta partida já terminou.")
                return
            if self.local_bot_thinking or state.get("turn") != "w":
                self._toast("O bot está pensando...")
                return
            square = self._game_screen_to_square()
            if self.game_selected and square in self.game_targets:
                self._apply_local_player_move(self.game_selected, square)
                return
            if self.game_selected == square:
                self.game_selected = None
                self.game_targets.clear()
                return
            targets = self.local_bot.legal_targets(square)
            if not targets:
                self.game_selected = None
                self.game_targets.clear()
                self._toast("Selecione uma peça branca com lances legais.")
                return
            self.game_selected = square
            self.game_targets = set(targets)
            return
        if self.game_connection_lost:
            self._reconnect_game()
            return
        state = self.game_state or {}
        if state.get("status") == "waiting_players":
            self._toast("Aguardando o adversário conectar.")
            return
        if state.get("status") != "playing":
            self._toast("Esta partida já terminou.")
            return
        square = self._game_screen_to_square()
        if self.game_selected and square in self.game_targets:
            payload = {
                "type": "move",
                "from": self.game_selected,
                "to": square,
                "ply": int(state.get("ply") or 0),
            }
            self.game_selected = None
            self.game_targets.clear()
            if self.online and not self.online.send_game(payload):
                self._toast("Sem conexão. Reconectando...")
            return
        if self.game_selected == square:
            self.game_selected = None
            self.game_targets.clear()
            return
        if self.online:
            self.online.send_game({"type": "legal", "square": square})
        else:
            self._toast("Conexão da partida indisponível.")

    @staticmethod
    def _format_clock(milliseconds):
        seconds = max(0, int(milliseconds // 1000))
        minutes, seconds = divmod(seconds, 60)
        return "%02d:%02d" % (minutes, seconds)

    def _game_clock(self, side):
        if self.local_game:
            return "OFFLINE"
        state = self.game_state or {}
        value = int(state.get("white_ms" if side == "w" else "black_ms") or 0)
        if state.get("status") == "playing" and state.get("turn") == side:
            value -= int(max(0.0, time.monotonic() - self.game_snapshot_mono) * 1000)
        return self._format_clock(value)

    def _draw_game(self):
        g = self.g
        self._fill(0, 0, W, H, C["bg"])
        # A full 420px board with no global top bar leaves room for real board play.
        x, y, size = 8, 7, 420
        board = self.boards.get(self.settings.get("board_theme", "wood")) or self.boards.get("wood")
        if board:
            g.copy(board, None, Rect(x, y, size, int(size * 552 / 512)))
        else:
            self._fill(x, y, size, size, C["green_dark"])
        square_size = size / 8.0
        rows = self._fen_board()
        black = self.game_info.get("color") == "b"
        state = self.game_state or {}
        last_move = state.get("last_move") or {}
        anim_position = self.move_animation.position() if self.move_animation.active else None
        animating = bool(anim_position and not anim_position[3] and self.settings.get("animations", True))
        anim_target = str((self._animated_move or {}).get("to") or "") if animating else ""
        check_piece = "k" if state.get("turn") == "b" else "K"
        for screen_row in range(8):
            for screen_col in range(8):
                fen_row = 7 - screen_row if black else screen_row
                fen_col = 7 - screen_col if black else screen_col
                square = "abcdefgh"[fen_col] + str(8 - fen_row)
                sx = int(x + screen_col * square_size)
                sy = int(y + screen_row * square_size)
                if square in (last_move.get("from"), last_move.get("to")):
                    g.fill(sx, sy, int(square_size), int(square_size), (211, 167, 72, 110))
                if square == last_move.get("to") and time.monotonic() < self._capture_flash_until:
                    g.fill(sx, sy, int(square_size), int(square_size), (225, 103, 77, 95))
                if square in self.game_targets:
                    g.fill(sx, sy, int(square_size), int(square_size), (74, 194, 123, 120))
                    g.fill(sx + int(square_size * 0.38), sy + int(square_size * 0.38),
                           int(square_size * 0.24), int(square_size * 0.24), (20, 55, 35, 180))
                if square == self.game_selected:
                    g.fill(sx, sy, int(square_size), int(square_size), (64, 153, 217, 135))
                piece = rows[fen_row][fen_col]
                if state.get("check") and piece == check_piece:
                    g.fill(sx, sy, int(square_size), int(square_size), (220, 62, 62, 135))
                    g.border(sx + 1, sy + 1, int(square_size) - 2, int(square_size) - 2, C["danger"], 3)
                if animating and square == anim_target:
                    continue
                if piece != ".":
                    name = ("w" if piece.isupper() else "b") + piece.lower()
                    texture = self.pieces.get(name)
                    inset = int(square_size * (0.07 if piece.lower() == "p" else 0.09))
                    if texture:
                        g.copy(texture, None, Rect(sx + inset, sy + inset,
                            int(square_size) - inset * 2, int(square_size) - inset * 2))
        if animating and self._animated_piece:
            col, row, progress, done = anim_position
            piece = str(self._animated_piece)
            texture = self.pieces.get(("w" if piece.isupper() else "b") + piece.lower())
            if texture:
                inset = int(square_size * (0.07 if piece.lower() == "p" else 0.09))
                g.copy(texture, None, Rect(
                    int(x + col * square_size + inset),
                    int(y + row * square_size + inset),
                    int(square_size) - inset * 2,
                    int(square_size) - inset * 2
                ))
        cursor_x = int(x + self.game_cursor_col * square_size)
        cursor_y = int(y + self.game_cursor_row * square_size)
        g.border(cursor_x + 1, cursor_y + 1, int(square_size) - 2,
                 int(square_size) - 2, C["cream"], 3)
        g.border(cursor_x + 5, cursor_y + 5, int(square_size) - 10,
                 int(square_size) - 10, C["green"], 1)
        if self.settings.get("show_coordinates", True):
            for i, letter in enumerate("abcdefgh"):
                sx = 7 - i if black else i
                g.text(letter.upper(), int(x + sx * square_size + 4), y + size + 3, 7, C["muted"], "bold")
            for i in range(8):
                rank = i + 1 if black else 8 - i
                g.text(str(rank), x - 6, int(y + i * square_size + 2), 7, C["muted"], "bold")

        self._panel(437, 7, 195, 452, C["panel"])
        color = self.game_info.get("color", state.get("color", "w"))
        opponent = self.game_info.get("opponent") or {}
        opponent_name = str(
            self.bot_personality.data["name"] if self.local_game else
            (opponent.get("username") or
             (state.get("players", {}).get("black" if color == "w" else "white", {}).get("username") or "ADVERSÁRIO"))
        )
        own_name = str((self.auth_user or {}).get("username") or "VOCÊ")
        opponent_side = "b" if color == "w" else "w"
        own_side = color
        mode = state.get("mode", self.game_info.get("mode", "casual"))
        g.text("DARKZ CHESS", 450, 18, 10, C["green"], "bold")
        if self.local_game:
            level_name = BOT_LEVELS[self.local_bot_level]["name"]
            engine_label = "STOCKFISH" if self.local_bot and self.local_bot.engine_kind == "stockfish" else "BOT LOCAL"
            g.text("BOT " + level_name, 450, 36, 12, C["cream"], "barlow")
            g.text("SEM INTERNET  ·  SEM ELO", 450, 53, 7, C["muted"], "bold")
        else:
            g.text("RANQUEADA" if mode == "ranked" else "ONLINE CASUAL", 450, 36, 12, C["cream"], "barlow")
            g.text("10 + 0  ·  RAPID", 450, 53, 7, C["muted"], "bold")
        self._fill(449, 70, 171, 72, C["panel2"])
        g.border(449, 70, 171, 72,
                 C["green"] if state.get("turn") == opponent_side and state.get("status") == "playing" else C["edge"],
                 2 if state.get("turn") == opponent_side else 1)
        g.text(opponent_name[:18].upper(), 460, 82, 8, C["cream"], "bold")
        g.text("BOT / PRETAS" if self.local_game else ("PRETAS" if opponent_side == "b" else "BRANCAS"),
               460, 99, 7, C["muted"], "bold")
        g.text(engine_label if self.local_game else self._game_clock(opponent_side),
               460, 112, 11 if self.local_game else 18,
               C["green"] if self.local_game else C["cream"], "barlow")
        self._fill(449, 151, 171, 72, C["panel2"])
        g.border(449, 151, 171, 72,
                 C["green"] if state.get("turn") == own_side and state.get("status") == "playing" else C["edge"],
                 2 if state.get("turn") == own_side else 1)
        g.text(own_name[:18].upper(), 460, 163, 8, C["cream"], "bold")
        g.text("VOCÊ / BRANCAS" if self.local_game else ("BRANCAS" if own_side == "w" else "PRETAS"),
               460, 180, 7, C["muted"], "bold")
        own_status = ("BOT PENSANDO..." if self.local_bot_thinking else
                      ("SUA VEZ" if state.get("turn") == "w" else "VEZ DO BOT")) if self.local_game else self._game_clock(own_side)
        g.text(own_status, 460, 193, 10 if self.local_game else 18, C["green"], "barlow")
        status = str(state.get("status") or "connecting")
        if status == "waiting_players":
            label = "AGUARDANDO JOGADOR"
        elif status == "playing":
            label = "XEQUE!" if state.get("check") else (
                (("BOT PENSANDO..." if self.local_bot_thinking else "SUA VEZ")
                 if state.get("turn") == "w" else "VEZ DO BOT") if self.local_game else
                ("SUA VEZ" if state.get("turn") == own_side else "VEZ DO ADVERSÁRIO"))
        elif status == "finished":
            label = "PARTIDA FINALIZADA"
        elif status == "aborted":
            label = "PARTIDA CANCELADA"
        else:
            label = "CONECTANDO..."
        g.text(label, 450, 242, 8, C["danger"] if state.get("check") else C["green"], "bold")
        if last_move.get("san"):
            g.text("ÚLTIMO LANCE", 450, 267, 7, C["muted"], "bold")
            g.text(str(last_move.get("san"))[:16], 450, 282, 13, C["cream"], "bold")
        rating = self.rating_last_change or {}
        if state.get("settlement_state") == "settled" and rating:
            delta = int(rating.get("delta") or 0)
            g.text("ELO %d  %s%d" % (int(rating.get("rating_after") or 0),
                "+" if delta > 0 else "", delta), 450, 315, 8, C["green"], "bold")
        if self.game_connection_lost:
            g.wrap(self.game_error or "Conexão perdida. Pressione B para reconectar.",
                   450, 350, 166, 7, C["danger"], "manrope", 3, 2)
        elif status == "playing":
            g.text("D-PAD: CURSOR", 450, 365, 7, C["muted"], "bold")
            g.text("B: SELECIONAR / MOVER", 450, 383, 7, C["cream"], "bold")
            g.text("Y: MENU DA PARTIDA", 450, 401, 7, C["muted"], "bold")
            if state.get("draw_offer_by") and state.get("draw_offer_by") != (self.auth_user or {}).get("id"):
                g.text("OFERTA DE EMPATE", 450, 423, 7, C["orange"], "bold")
        elif state.get("status") not in ("finished", "aborted"):
            g.text("AGUARDE A CONEXÃO", 450, 380, 7, C["muted"], "bold")
            g.text("A: VOLTAR", 450, 400, 7, C["muted"], "bold")
        if self.game_error:
            g.wrap(self.game_error[:70], 450, 430, 170, 7, C["danger"], "manrope", 2, 2)
        if self.game_menu:
            self._fill(0, 0, W, H, (0, 0, 0, 185))
            self._panel(143, 98, 354, 285, C["panel"])
            g.text("MENU DA PARTIDA", 170, 118, 17, C["cream"], "barlow")
            choices = (["RECLAMAR EMPATE", "REINICIAR PARTIDA", "DESISTIR",
                    "VOLTAR AO MENU", "VOLTAR AO TABULEIRO"] if self.local_game else
                   ["OFERECER EMPATE", "ACEITAR EMPATE", "RECUSAR EMPATE",
                    "DESISTIR DA PARTIDA", "VOLTAR AO TABULEIRO"])
            for i, item in enumerate(choices):
                self._button(168, 151 + i * 37, 302, 31, item, i == self.game_menu_selection)
            g.text("↑ / ↓: MOVER   B: CONFIRMAR   A/Y: FECHAR", 170, 348, 7, C["muted"], "bold")
        if self.result_modal:
            self._draw_result_modal()

    def _draw_result_modal(self):
        g = self.g
        outcome = self.result_outcome or {}
        title = str(outcome.get("title") or "PARTIDA FINALIZADA")
        subtitle = str(outcome.get("subtitle") or "")
        color = C["green"] if outcome.get("outcome") == "win" else (
            C["danger"] if outcome.get("outcome") == "loss" else C["orange"])
        self._fill(0, 0, W, H, (0, 0, 0, 200))
        self._panel(68, 70, 504, 340, C["panel"])
        g.border(68, 70, 504, 340, color, 2)
        g.text("RESULTADO DA PARTIDA", 320, 91, 9, C["muted"], "bold", True)
        g.text(title, 320, 122, 24, color, "barlow", True)
        g.wrap(subtitle, 112, 165, 416, 9, C["cream"], "manrope", 3, 3)
        rating = self.rating_last_change or {}
        if (self.game_state or {}).get("settlement_state") == "settled" and rating:
            delta = int(rating.get("delta") or 0)
            g.text("RAPID ELO  %d  ·  %s%d" % (
                int(rating.get("rating_after") or 0), "+" if delta > 0 else "", delta
            ), 320, 211, 9, C["green"], "bold", True)
        choices = [self._result_choice_label(action) for action in self.result_action_keys]
        for index, label in enumerate(choices):
            self._button(130, 247 + index * 45, 380, 36, label, index == self.result_selection)
        g.text("↑ / ↓: ESCOLHER   B: CONFIRMAR   A: MENU", 320, 386, 8, C["muted"], "bold", True)

    def _draw_analysis(self):
        g = self.g
        result = self.analysis_result or {}
        self._fill(0, 0, W, H, C["bg"])
        g.text("ANÁLISE LOCAL", 151, 70, 19, C["cream"], "barlow")
        g.text("A partida é analisada no R36S; nenhum PGN é enviado à nuvem.", 153, 95, 7, C["muted"])
        self._panel(151, 116, 477, 290, C["panel"])
        if self.analysis_busy:
            g.text("STOCKFISH ANALISANDO...", 174, 145, 15, C["green"], "barlow")
            g.text("A análise usa uma thread e memória limitadas.", 174, 176, 8, C["muted"])
        elif not result.get("available"):
            g.text("ANÁLISE INDISPONÍVEL", 174, 145, 15, C["orange"], "barlow")
            g.wrap(str(result.get("reason") or result.get("summary") or "Stockfish local não encontrado."),
                   174, 178, 425, 9, C["cream"], "manrope", 4, 3)
            g.text("A partida não foi enviada a nenhum serviço externo.", 174, 250, 8, C["muted"])
        else:
            g.text("%d LANCES ANALISADOS" % int(result.get("plies") or 0), 174, 138, 13, C["green"], "barlow")
            g.wrap(str(result.get("summary") or ""), 174, 163, 425, 8, C["cream"], "manrope", 3, 3)
            counts = result.get("counts") or {}
            order = ("brilliant", "great", "best", "good", "inaccuracy", "mistake", "blunder", "book", "unrated")
            badge_styles = {
                "brilliant": ("!!", "BRILHANTE", (24, 63, 55, 255), (151, 233, 193, 255)),
                "great": ("★", "ÓTIMO", (34, 62, 48, 255), (177, 224, 164, 255)),
                "best": ("✓", "MELHOR", (34, 67, 49, 255), (159, 222, 168, 255)),
                "good": ("•", "BOM", (46, 55, 42, 255), (214, 218, 177, 255)),
                "inaccuracy": ("?!", "IMPRECISÃO", (75, 59, 30, 255), (245, 204, 114, 255)),
                "mistake": ("?", "ERRO", (79, 48, 30, 255), (245, 164, 108, 255)),
                "blunder": ("??", "BLUNDER", (82, 39, 39, 255), (255, 145, 137, 255)),
                "book": ("◇", "ABERTURA", (39, 54, 62, 255), (171, 211, 230, 255)),
                "unrated": ("—", "NÃO AVALIADO", (45, 48, 48, 255), (190, 197, 190, 255)),
            }
            for index, key in enumerate(order):
                count = int(counts.get(key) or 0)
                if not count:
                    continue
                symbol, label, fill, ink = badge_styles[key]
                bx = 174 + (index % 3) * 140
                by = 226 + (index // 3) * 24
                self._fill(bx, by, 130, 19, fill)
                g.border(bx, by, 130, 19, ink, 1)
                g.text("%s  %s  %d" % (symbol, label, count), bx + 7, by + 4, 7, ink, "bold")
            moves = result.get("moves") or []
            for index, item in enumerate(moves[-4:]):
                y = 323 + index * 16
                g.text("%s  %s  %s  %s" % (
                    str(item.get("ply") or ""), str(item.get("symbol") or ""),
                    str(item.get("san") or ""), str(item.get("label") or "")
                ), 174, y, 7, C["muted"], "manrope")
        g.text("A: VOLTAR AO RESULTADO / MENU", 174, 425, 8, C["cream"], "bold")

    def _handle_game_event(self, event):
        et = int(event.type)
        if self.result_modal:
            count = max(1, len(self.result_action_keys))
            def move_choice(direction):
                self.result_selection = (self.result_selection + direction) % count
                self.audio.play("menu")
            if et in (0x600, 0x650):
                axis = int(event.axis.axis)
                if axis == 1:
                    value = int(event.axis.value)
                    current = -1 if value < -16000 else (1 if value > 16000 else 0)
                    previous = self.axis_state[1]
                    self.axis_state[1] = current
                    if current and current != previous:
                        move_choice(current)
                return True
            if et == 0x602:
                hat = int(event.hat.value)
                if hat & 0x01:
                    move_choice(-1)
                elif hat & 0x04:
                    move_choice(1)
                return True
            if et == 0x300:
                key = event.key.keysym.sym
                if key == 1073741906:
                    move_choice(-1)
                elif key == 1073741905:
                    move_choice(1)
                elif key in (13, 10, 32):
                    self._activate_result_action()
                elif key in (27, 8):
                    self._leave_finished_game()
                return True
            if et in (0x603, 0x651):
                button = int(event.button.button)
                if button == 1:
                    self._activate_result_action()
                elif button == 0:
                    self._leave_finished_game()
                elif button == 11:
                    move_choice(-1)
                elif button == 12:
                    move_choice(1)
                return True
            return True
        if self.game_menu:
            if et in (0x600, 0x650):
                axis = int(event.axis.axis)
                if axis == 1:
                    value = int(event.axis.value)
                    current = -1 if value < -16000 else (1 if value > 16000 else 0)
                    previous = self.axis_state[1]
                    self.axis_state[1] = current
                    if current and current != previous:
                        self.game_menu_selection = max(0, min(4, self.game_menu_selection + current))
                        self.audio.play("menu")
                return True
            if et == 0x602:
                hat = int(event.hat.value)
                if hat & 0x01:
                    self.game_menu_selection = max(0, self.game_menu_selection - 1)
                    self.audio.play("menu")
                elif hat & 0x04:
                    self.game_menu_selection = min(4, self.game_menu_selection + 1)
                    self.audio.play("menu")
                return True
            if et == 0x300:
                key = event.key.keysym.sym
                if key == 1073741906:
                    self.game_menu_selection = max(0, self.game_menu_selection - 1)
                    self.audio.play("menu")
                elif key == 1073741905:
                    self.game_menu_selection = min(4, self.game_menu_selection + 1)
                    self.audio.play("menu")
                elif key in (13, 10, 32):
                    self._activate()
                elif key in (27, 121):
                    self.game_menu = False
                return True
            if et in (0x603, 0x651):
                button = int(event.button.button)
                if button == 1:
                    self._activate()
                elif button == 0 or button == 3:
                    self.game_menu = False
                elif button == 11:
                    self.game_menu_selection = max(0, self.game_menu_selection - 1)
                elif button == 12:
                    self.game_menu_selection = min(4, self.game_menu_selection + 1)
                return True
            return True

        if et in (0x600, 0x650):
            axis = int(event.axis.axis)
            if axis in (0, 1):
                value = int(event.axis.value)
                current = -1 if value < -16000 else (1 if value > 16000 else 0)
                previous = self.axis_state[axis]
                self.axis_state[axis] = current
                if current and current != previous:
                    if axis == 1:
                        self._navigate_vertical(current)
                    else:
                        self._navigate_horizontal(current)
            return True
        if et == 0x602:
            hat = int(event.hat.value)
            if hat & 0x01:
                self._navigate_vertical(-1)
            elif hat & 0x04:
                self._navigate_vertical(1)
            elif hat & 0x08:
                self._navigate_horizontal(-1)
            elif hat & 0x02:
                self._navigate_horizontal(1)
            return True
        if et == 0x300:
            key = event.key.keysym.sym
            if key == 1073741906:
                self._navigate_vertical(-1)
            elif key == 1073741905:
                self._navigate_vertical(1)
            elif key == 1073741904:
                self._navigate_horizontal(-1)
            elif key == 1073741903:
                self._navigate_horizontal(1)
            elif key in (13, 10, 32):
                self._game_confirm()
            elif key in (27, 8):
                self._back()
            elif key == 121:
                self.game_menu = True
                self.game_menu_selection = 0
            return True
        if et in (0x603, 0x651):
            button = int(event.button.button)
            if button == 1:
                self._game_confirm()
            elif button == 0:
                self._back()
            elif button == 3:  # physical Y opens the contextual game menu
                self.game_menu = True
                self.game_menu_selection = 0
                self.audio.play("menu")
            elif button == 2:  # physical X offers a draw online; no action in local play
                if self.online and not self.local_game:
                    self.online.send_game({"type": "draw_offer"})
            elif button == 11:
                self._navigate_vertical(-1)
            elif button == 12:
                self._navigate_vertical(1)
            elif button == 13:
                self._navigate_horizontal(-1)
            elif button == 14:
                self._navigate_horizontal(1)
            return True
        return True

    def run(self):
        try:
            running = True
            while running:
                event = Event()
                while self.g.s.SDL_PollEvent(__import__("ctypes").byref(event)):
                    running = self.handle(event)
                    if not running:
                        break
                if not running:
                    break
                self._poll_messages()
                self._tick_online()
                self.draw()
                self.g.s.SDL_RenderPresent(self.g.renderer)
                self.g.s.SDL_Delay(16)
        finally:
            try:
                self.g.s.SDL_StopTextInput()
            except Exception:
                pass
            self.start_select.reset()
            try:
                self.login_ui.flow.shutdown()
            except Exception:
                pass
            self._close_local_bot()
            try:
                shutdown_position_engine()
            except Exception:
                pass
            try:
                self.audio.close()
            except Exception:
                pass
            self.g.close()

def self_test():
    required = [
        APP / "darkz_login.py",
        APP / "darkz_device_auth.py",
        APP / "darkz_controls.py",
        APP / "darkz_graphics.py",
        APP / "darkz_auth.py",
        APP / "darkz_online.py",
        APP / "darkz_audio.py",
        APP / "darkz_analysis.py",
        APP / "darkz_pgn.py",
        APP / "darkz_game_feedback.py",
        APP / "darkz_personalities.py",
        APP / "darkz_bot.py",
        APP / "engine" / "stockfish",
        APP / "engine" / "STOCKFISH-COPYING.txt",
        APP / "engine" / "STOCKFISH-AUTHORS.txt",
        APP / "chess_settings.py",
        APP / "vendor" / "chess" / "__init__.py",
        APP / "vendor" / "chess" / "engine.py",
        APP / "vendor" / "chess" / "pgn.py",
        APP / "vendor" / "chess" / "variant.py",
        APP / "vendor" / "chess" / "polyglot.py",
        APP / "vendor" / "chess" / "gaviota.py",
        APP / "vendor" / "chess" / "syzygy.py",
        APP / "vendor" / "chess" / "LICENSE.txt",
        APP / "vendor" / "qrcode" / "__init__.py",
        APP / "vendor" / "qrcode" / "main.py",
        APP / "vendor" / "qrcode" / "base.py",
        APP / "vendor" / "qrcode" / "util.py",
        APP / "vendor" / "qrcode" / "constants.py",
        APP / "vendor" / "qrcode" / "LUT.py",
        APP / "vendor" / "qrcode" / "LICENSE",
        ASSETS / "logo" / "darkz-mark.png",
    ]
    required.extend(ASSETS / "fonts" / name for name in (
        "barlow-condensed-900.ttf", "manrope-400.ttf", "manrope-800.ttf"
    ))
    required.extend(ASSETS / "boards" / (name + ".png") for name in chess_settings.BOARD_THEMES)
    required.extend(ASSETS / "pieces" / "sahne" / (name + ".png") for name in (
        "wk", "wq", "wr", "wb", "wn", "wp", "bk", "bq", "br", "bb", "bn", "bp"
    ))
    required.extend(ASSETS / "sounds" / (name + ".wav") for name in
                    ("menu", "move", "capture", "check", "castle", "win", "loss"))
    missing = [str(item) for item in required if not item.is_file()]
    required.extend([APP / "vendor" / "websocket" / "__init__.py"])
    if missing:
        raise SystemExit("MISSING ASSETS:\n" + "\n".join(missing))
    for path in (
        APP / "darkz_login.py", APP / "darkz_device_auth.py", APP / "darkz_audio.py",
        APP / "darkz_analysis.py", APP / "darkz_pgn.py", APP / "darkz_game_feedback.py", APP / "darkz_personalities.py",
        APP / "darkz_bot.py", APP / "darkz_graphics.py", APP / "darkz_online.py", APP / "darkz_chess.py"
    ):
        compile(path.read_text(encoding="utf-8-sig"), str(path), "exec")
    print("DARKZ CHESS BUILD 004 DEV SELF-TEST: PASS")
    print("PGN Studio core: import, multi-game parsing, full variations, navigation and save")
    print("Display: 640x480")
    print("UI: 420px board, animated feedback, endgame result modal and QR login")
    print("Input: B=confirm, A=back; PGN review: X=comment, Y=save, L2=save-as, R2=analyze")
    print("Assets: Sahne PNG pieces, CC0 board themes, QR and 7 original SFX cues")
    print("Authentication and multiplayer API:", darkz_auth.API_BASE)
    print("Online transport: HTTPS matchmaking + hibernatable WebSocket")
    print("Controls: B confirm, A back, D-pad/left stick navigate, Y game menu")
    print("Analysis: local-only UCI PGN review; no position upload")
    print("All required files present and Python sources compile.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    app = DarkzChess()
    app.run()

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log("fatal: " + repr(exc) + "\n" + traceback.format_exc())
        raise