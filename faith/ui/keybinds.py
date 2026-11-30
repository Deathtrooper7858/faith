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
