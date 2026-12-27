from __future__ import annotations
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

API_BASE = os.environ.get(
    "DARKZ_API_URL",
    "https://darkz-chess-api.enzolas140.workers.dev"
).rstrip("/")
ACCOUNT_FILE = Path.home() / ".config" / "darkz-chess" / "account.json"
USER_AGENT = "DARKZ-CHESS-R36S/0.3.0-dev"

class AuthError(RuntimeError):
    pass

def _read_json(path: str, method: str = "GET", token: str = "", payload: dict | None = None, timeout: int = 15) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(API_BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            message = str(body.get("error") or ("HTTP " + str(exc.code)))
        except Exception:
            message = "Server returned HTTP " + str(exc.code)
        raise AuthError(message) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AuthError("Could not reach DARKZ CHESS server: " + str(exc)) from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise AuthError("DARKZ CHESS server returned an invalid response.") from None
    if not isinstance(result, dict):
        raise AuthError("DARKZ CHESS server returned an unexpected response.")
    return result

def health() -> dict:
    result = _read_json("/api/health", timeout=8)
    if not result.get("ok"):
        raise AuthError("DARKZ CHESS server is not ready.")
    return result

def authenticate(mode: str, username: str, password: str) -> dict:
    if mode not in ("login", "register"):
        raise AuthError("Invalid authentication mode.")
    result = _read_json("/api/auth/" + mode, "POST", payload={"username": username, "password": password}, timeout=25)
    token = str(result.get("token") or "")
    user = result.get("user")
    if not token or not isinstance(user, dict):
        raise AuthError("DARK LOGIN did not return a valid session.")
    save_session(token, user)
    return {"token": token, "user": user, "expires_at": result.get("expires_at")}

def save_session(token: str, user: dict) -> None:
    ACCOUNT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = ACCOUNT_FILE.with_name(ACCOUNT_FILE.name + ".tmp")
    temporary.write_text(
        json.dumps({"token": token, "username": str(user.get("username") or "")}, ensure_ascii=False),
        encoding="utf-8",
    )
    try:
        temporary.chmod(0o600)
    except OSError:
        pass
    os.replace(str(temporary), str(ACCOUNT_FILE))
    try:
        ACCOUNT_FILE.chmod(0o600)
    except OSError:
        pass

def load_session() -> dict | None:
    try:
        data = json.loads(ACCOUNT_FILE.read_text(encoding="utf-8"))
        token = str(data.get("token") or "")
        if len(token) < 30:
            return None
        return {"token": token, "username": str(data.get("username") or "")}
    except (OSError, ValueError, TypeError):
        return None

def current_user(token: str) -> dict:
    result = _read_json("/api/me", token=token, timeout=12)
    user = result.get("user")
    if not result.get("ok") or not isinstance(user, dict):
        raise AuthError("DARK LOGIN session is no longer valid.")
    return user

def logout(token: str) -> None:
    try:
        _read_json("/api/auth/logout", "POST", token=token, payload={}, timeout=8)
    finally:
        try:
            ACCOUNT_FILE.unlink()
        except OSError:
            pass

def clear_session() -> None:
    try:
        ACCOUNT_FILE.unlink()
    except OSError:
        pass
