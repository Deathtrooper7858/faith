"""Configuración persistente de teclas (keybinds) para PC, Web y .exe."""
import json
import os
import pygame
from .. import save

DEFAULT_KEYBINDS = {
    "up": pygame.K_w,
    "down": pygame.K_s,
    "left": pygame.K_a,
    "right": pygame.K_d,
    "run": pygame.K_LSHIFT,
    "dash": pygame.K_SPACE,
    "interact": pygame.K_e,
    "inventory": pygame.K_i,
    "quests": pygame.K_j,
    "map": pygame.K_m,
    "trade": pygame.K_x,
    "chat": pygame.K_t,
    "eat": pygame.K_f,
    "drop": pygame.K_q,
    "mute": pygame.K_n,
}

KEYBIND_ORDER = [
    ("up", "Mover arriba"),
    ("down", "Mover abajo"),
    ("left", "Mover izquierda"),
    ("right", "Mover derecha"),
    ("run", "Correr"),
    ("dash", "Esquivar"),
    ("interact", "Interactuar / Hablar"),
    ("inventory", "Inventario / Mochila"),
    ("quests", "Misiones y Grupo"),
    ("map", "Mapa del mundo"),
    ("trade", "Intercambio (Trade)"),
    ("chat", "Abrir chat"),
    ("eat", "Comer / Beber"),
    ("drop", "Soltar objeto"),
    ("mute", "Silenciar sonido"),
]


def _kb_path():
    return os.path.join(save.save_dir(), "keybinds.json")


def load_keybinds():
    kb = dict(DEFAULT_KEYBINDS)
    path = _kb_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k in kb and isinstance(v, int):
                        kb[k] = v
        except (OSError, ValueError):
            pass
    return kb


def save_keybinds(kb):
    try:
        with open(_kb_path(), "w", encoding="utf-8") as f:
            json.dump({k: int(v) for k, v in kb.items() if k in DEFAULT_KEYBINDS}, f)
    except OSError:
        pass


def key_label(code):
    try:
        return pygame.key.name(int(code)).upper()
    except Exception:
        return "?"


DEFAULT_GAMEPAD_BINDS = {
    "attack": 0,      # A / Cruz
    "dash": 1,        # B / Círculo
    "interact": 2,    # X / Cuadrado
    "eat": 3,         # Y / Triángulo
    "slot_prev": 4,   # LB / L1
    "slot_next": 5,   # RB / R1
    "run": 6,         # LT / L2
    "drop": 7,        # RT / R2
    "inventory": 8,   # Back / Share
    "pause": 9,       # Start / Options
    "quests": 12,     # D-Pad Arriba
    "map": 13,        # D-Pad Abajo
    "trade": 14,      # D-Pad Izquierda
    "chat": 15,       # D-Pad Derecha
}

GAMEPAD_ORDER = [
    ("attack", "Atacar / Usar"),
    ("dash", "Esquivar (Dash)"),
    ("interact", "Interactuar / Hablar"),
    ("eat", "Comer / Beber"),
    ("run", "Correr"),
    ("slot_prev", "Hotbar anterior"),
    ("slot_next", "Hotbar siguiente"),
    ("inventory", "Inventario / Mochila"),
    ("quests", "Misiones y Grupo"),
    ("map", "Mapa del mundo"),
    ("trade", "Intercambio (Trade)"),
    ("chat", "Abrir chat"),
    ("drop", "Soltar objeto"),
    ("pause", "Pausa / Menú"),
]

_GP_LABELS = {
    0: "A / Cruz (0)",
    1: "B / Círc. (1)",
    2: "X / Cuad. (2)",
    3: "Y / Trián. (3)",
    4: "LB / L1 (4)",
    5: "RB / R1 (5)",
    6: "LT / L2 (6)",
    7: "RT / R2 (7)",
    8: "Select (8)",
    9: "Start (9)",
    10: "L3 (10)",
    11: "R3 (11)",
    12: "D-Arriba (12)",
    13: "D-Abajo (13)",
    14: "D-Izq. (14)",
    15: "D-Der. (15)",
}


def gamepad_btn_label(code):
    try:
        c = int(code)
        return _GP_LABELS.get(c, f"Btn {c}")
    except Exception:
        return "?"


def _gp_path():
    return os.path.join(save.save_dir(), "gamepad_binds.json")


def load_gamepad_binds():
    gb = dict(DEFAULT_GAMEPAD_BINDS)
    path = _gp_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k in gb and isinstance(v, int):
                        gb[k] = v
        except (OSError, ValueError):
            pass
    return gb


def save_gamepad_binds(gb):
    try:
        with open(_gp_path(), "w", encoding="utf-8") as f:
            json.dump({k: int(v) for k, v in gb.items() if k in DEFAULT_GAMEPAD_BINDS}, f)
    except OSError:
        pass


def _prefs_path():
    return os.path.join(save.save_dir(), "prefs.json")


def load_prefs():
    prefs = {"show_coords": False}
    path = _prefs_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                prefs.update(raw)
        except (OSError, ValueError):
            pass
    return prefs


def save_prefs(prefs):
    try:
        with open(_prefs_path(), "w", encoding="utf-8") as f:
            json.dump(dict(prefs), f)
    except OSError:
        pass
