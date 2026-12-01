"""Configuración de conexión Supabase y perfil local del jugador."""
import hashlib
import json
import os
import uuid
from .. import save

_ENV_LOADED = False

# Configuración pública por defecto (solo clave publishable, nunca service_role)
DEFAULT_SUPABASE_URL = "https://ydhyhtaticktwbeceoyw.supabase.co"
DEFAULT_SUPABASE_PUBLISHABLE_KEY = "sb_publishable_YJeM9GVDhq7lc525zsJpWg_mtpY3k_W"


def load_dotenv():
    """Carga variables desde .env en la raíz del proyecto si existen."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env_path = os.path.join(root, ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except OSError:
        pass


def get_supabase_config():
    """Devuelve (url, publishable_key) desde el entorno o configuración pública por defecto."""
    load_dotenv()
    url = (os.environ.get("SUPABASE_URL", "").strip() or DEFAULT_SUPABASE_URL).rstrip("/")
    key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
        or os.environ.get("SUPABASE_ANON_KEY", "").strip()
        or DEFAULT_SUPABASE_PUBLISHABLE_KEY
    )
    return url, key


def is_configured():
    url, key = get_supabase_config()
    return bool(url and key)


def hash_room_password(password: str) -> str:
    """Hash SHA-256 determinista para contraseñas de salas privadas."""
    if not password:
        return ""
    return hashlib.sha256(f"faith_room:{password}".encode("utf-8")).hexdigest()


def _profile_path():
    return os.path.join(save.save_dir(), "player_profile.json")


def load_player_profile():
    """Carga o genera el perfil local (player_id + nickname + sesión Auth)."""
    raw = save.store_read_text("player_profile.json")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and data.get("player_id"):
                return {
                    "player_id": str(data["player_id"]),
                    "nickname": str(data.get("nickname") or "Superviviente")[:18],
                    "auth_email": str(data.get("auth_email") or ""),
                    "auth_user_id": str(data.get("auth_user_id") or ""),
                    "access_token": str(data.get("access_token") or ""),
                    "refresh_token": str(data.get("refresh_token") or ""),
                }
        except (ValueError, TypeError):
            pass
    profile = {
        "player_id": str(uuid.uuid4()),
        "nickname": f"Viajero-{uuid.uuid4().hex[:4].upper()}",
        "auth_email": "",
        "auth_user_id": "",
        "access_token": "",
        "refresh_token": "",
    }
    save_player_profile(profile["player_id"], profile["nickname"], profile)
    return profile


def save_player_profile(player_id: str, nickname: str, extra: dict = None):
    """Guarda el perfil local del jugador de forma segura."""
    clean_nick = (nickname or "Superviviente").strip()[:18] or "Superviviente"
    payload = {
        "player_id": player_id,
        "nickname": clean_nick,
        "auth_email": (extra or {}).get("auth_email", ""),
        "auth_user_id": (extra or {}).get("auth_user_id", ""),
        "access_token": (extra or {}).get("access_token", ""),
        "refresh_token": (extra or {}).get("refresh_token", ""),
    }
    save.store_write_text("player_profile.json", json.dumps(payload))


def account_storage_key(profile):
    p = profile or {}
    return str(p.get("auth_user_id") or p.get("player_id") or "default")[:24]


def load_saved_rooms(account_key):
    """Carga las salas creadas o visitadas por esta cuenta para acceso rápido."""
    raw = save.store_read_text(f"saved_rooms_{account_key}.json")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [r for r in data if isinstance(r, dict) and r.get("code") and not r.get("is_general")]
        except (ValueError, TypeError):
            pass
    return []


def save_visited_room(account_key, room, password="", owned=False):
    """Guarda una sala creada o visitada por la cuenta para entrar sin reintroducir el código."""
    if not room or room.get("is_general") or not room.get("code"):
        return
    rooms = load_saved_rooms(account_key)
    code = str(room["code"]).strip().upper()
    existing = next((r for r in rooms if str(r.get("code", "")).upper() == code), None)
    entry = {
        "id": str(room.get("id") or (existing or {}).get("id") or ""),
        "code": code,
        "name": str(room.get("name") or (existing or {}).get("name") or "Sala"),
        "seed": int(room.get("seed") or (existing or {}).get("seed") or 202601),
        "is_private": bool(room.get("is_private", False)),
        "password": str(password if password else (existing or {}).get("password") or ""),
        "owned": bool(owned or (existing or {}).get("owned", False)),
        "is_general": False,
    }
    rooms = [entry] + [r for r in rooms if str(r.get("code", "")).upper() != code]
    save.store_write_text(f"saved_rooms_{account_key}.json", json.dumps(rooms[:12]))
