from __future__ import annotations
import json
import os
from pathlib import Path

DEFAULTS = {
    "language": "pt-BR",
    "board_theme": "wood",
    "piece_set": "sahne",
    "sound": True,
    "sound_muted": False,
    "sound_volume": 70,
    "show_coordinates": True,
    "animations": True,
    "bot_personality": "nova",
    "bot_dialogue": True,
}
SUPPORTED_LANGUAGES = ("pt-BR", "en")
BOARD_THEMES = ("wood", "marble", "glass", "classic")

def settings_path() -> Path:
    override = os.environ.get("DARKZ_CHESS_SETTINGS_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "darkz-chess" / "settings.json"

def load_settings() -> dict:
    result = dict(DEFAULTS)
    try:
        loaded = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            result.update(loaded)
    except (OSError, ValueError, TypeError):
        pass
    if result.get("language") not in SUPPORTED_LANGUAGES:
        result["language"] = DEFAULTS["language"]
    if result.get("board_theme") not in BOARD_THEMES:
        result["board_theme"] = DEFAULTS["board_theme"]
    if result.get("piece_set") != "sahne":
        result["piece_set"] = "sahne"
    result["sound"] = bool(result.get("sound", True))
    result["sound_muted"] = bool(result.get("sound_muted", False))
    try:
        result["sound_volume"] = max(0, min(100, int(result.get("sound_volume", 70))))
    except (TypeError, ValueError):
        result["sound_volume"] = DEFAULTS["sound_volume"]
    result["show_coordinates"] = bool(result.get("show_coordinates", True))
    result["animations"] = bool(result.get("animations", True))
    if result.get("bot_personality") not in ("nova", "brasa", "nox"):
        result["bot_personality"] = "nova"
    result["bot_dialogue"] = bool(result.get("bot_dialogue", True))
    return result

def save_settings(settings: dict) -> None:
    data = dict(DEFAULTS)
    if isinstance(settings, dict):
        data.update(settings)
    if data.get("language") not in SUPPORTED_LANGUAGES:
        data["language"] = DEFAULTS["language"]
    if data.get("board_theme") not in BOARD_THEMES:
        data["board_theme"] = DEFAULTS["board_theme"]
    data["piece_set"] = "sahne"
    if data.get("bot_personality") not in ("nova", "brasa", "nox"):
        data["bot_personality"] = "nova"
    data["bot_dialogue"] = bool(data.get("bot_dialogue", True))
    data["sound"] = bool(data.get("sound", True))
    data["sound_muted"] = bool(data.get("sound_muted", False))
    try:
        data["sound_volume"] = max(0, min(100, int(data.get("sound_volume", 70))))
    except (TypeError, ValueError):
        data["sound_volume"] = DEFAULTS["sound_volume"]
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        temporary.chmod(0o600)
    except OSError:
        pass
    os.replace(str(temporary), str(path))
