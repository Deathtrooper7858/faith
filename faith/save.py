"""Guardado y carga de partidas (JSON, escritura atómica con backup en PC y localStorage en Web/APK)."""
import json
import os
import shutil
import sys

VERSION = 2
_dir_cache = None
_last_env_dir = None
_LS_PREFIX = "faith_surviving_"


def is_web():
    return sys.platform == "emscripten" or "pygbag" in sys.modules


def _web_ls():
    if not is_web():
        return None
    try:
        import platform
        win = getattr(platform, "window", None)
        if win is not None:
            ls = getattr(win, "localStorage", None)
            if ls is not None:
                return ls
            return win.eval("window.localStorage")
    except Exception:
        pass
    return None


def store_read_text(filename):
    """Lee un archivo de texto desde localStorage (Web/APK) o desde save_dir() (PC)."""
    ls = _web_ls()
    if ls is not None:
        try:
            val = ls.getItem(_LS_PREFIX + filename)
            if val is not None and str(val) != "null" and str(val) != "":
                return str(val)
        except Exception:
            pass
    path = os.path.join(save_dir(), filename)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except OSError:
            pass
    return None


def store_write_text(filename, text):
    """Escribe texto en localStorage (Web/APK) y/o de forma atómica en save_dir() (PC)."""
    ls = _web_ls()
    if ls is not None:
        try:
            ls.setItem(_LS_PREFIX + filename, text)
        except Exception:
            pass
    path = os.path.join(save_dir(), filename)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        pass
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def store_exists(filename):
    ls = _web_ls()
    if ls is not None:
        try:
            val = ls.getItem(_LS_PREFIX + filename)
            if val is not None and str(val) != "null" and str(val) != "":
                return True
        except Exception:
            pass
    return os.path.isfile(os.path.join(save_dir(), filename))


def store_delete(filename):
    ls = _web_ls()
    if ls is not None:
        try:
            ls.removeItem(_LS_PREFIX + filename)
        except Exception:
            pass
    path = os.path.join(save_dir(), filename)
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def save_dir():
    global _dir_cache, _last_env_dir
    env_dir = os.environ.get("FAITH_SAVE_DIR")
    if _dir_cache is not None and env_dir == _last_env_dir and os.path.isdir(_dir_cache):
        return _dir_cache

    _last_env_dir = env_dir
    base = env_dir
    if not base:
        if sys.platform.startswith("win"):
            base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "FaithOfSurviving")
        else:
            base = os.path.join(os.path.expanduser("~"), ".faith_of_surviving")
    try:
        os.makedirs(base, exist_ok=True)
        test = os.path.join(base, ".w")
        with open(test, "w") as f:
            f.write("1")
        os.remove(test)
    except OSError:
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "saves")
        os.makedirs(base, exist_ok=True)

    _dir_cache = base
    return base


def save_path():
    return os.path.join(save_dir(), "savegame.json")


def bak_path():
    return os.path.join(save_dir(), "savegame.json.bak")


def exists():
    return store_exists("savegame.json") or store_exists("savegame.json.bak")


def write(data):
    data["v"] = VERSION
    raw = json.dumps(data, separators=(",", ":"))
    prev = store_read_text("savegame.json")
    if prev is not None:
        store_write_text("savegame.json.bak", prev)
    store_write_text("savegame.json", raw)


def read():
    for name in ("savegame.json", "savegame.json.bak"):
        raw = store_read_text(name)
        if not raw:
            continue
        try:
            d = json.loads(raw)
            if isinstance(d, dict) and d.get("v") == VERSION:
                return d
        except (ValueError, TypeError):
            continue
    return None


def delete():
    store_delete("savegame.json")
    store_delete("savegame.json.bak")
    store_delete("savegame.json.tmp")
