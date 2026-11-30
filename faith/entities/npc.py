"""NPCs de aldeas y puntos de interés con misiones y diálogo."""
import math
import pygame

from .. import assets, settings as S
from ..ui import widgets as W
from ..world import terrain as T
from ..world.quests import QUESTS

TS = S.TILE

NPC_DEFS = [
    {"id": "guide", "name": "Aldeano Guía", "role": "Aldea del Refugio", "quest": "gather_wood",
     "tint": (190, 235, 190), "offset": (190, -130), "greeting": "¡Bienvenido! Necesitamos madera para reforzar el refugio."},
    {"id": "smith", "name": "Herrero", "role": "Aldea del Refugio", "quest": "stone_tools",
     "tint": (245, 200, 165), "offset": (310, -170), "greeting": "La fragua necesita piedra buena. ¿Puedes ayudarme?"},
    {"id": "hunter", "name": "Cazador", "role": "Puesto de Cazadores", "quest": "hunt_skeletons",
     "tint": (220, 175, 175), "offset": (-420, 260), "greeting": "Los no-muertos acechan al caer el sol. Mantente alerta."},
    {"id": "miner", "name": "Minero", "role": "Campamento Minero", "quest": "cave_iron",
     "tint": (180, 205, 245), "offset": (620, 420), "greeting": "En las cuevas hay hierro puro, pero lleva antorchas."},
    {"id": "healer", "name": "Curandero", "role": "Santuario del Bosque", "quest": "alchemist_herbs",
     "tint": (235, 210, 245), "offset": (-540, -380), "greeting": "Con fibras vegetales puedo preparar suministros para el viaje."},
]


class NPC:
    """Personaje no jugable en aldeas y puntos de interés."""

    def __init__(self, spec, x, y):
        self.id = spec["id"]
        self.name = spec["name"]
        self.role = spec["role"]
        self.quest_id = spec["quest"]
        self.tint = spec["tint"]
        self.greeting = spec["greeting"]
        self.x = float(x)
        self.y = float(y)
        self.t = 0.0

    @property
    def sort_y(self):
        return self.y

    def update(self, dt):
        self.t += dt

    def draw(self, surf, cx, cy, quests=None):
        sx, sy = self.x - cx, self.y - cy
        if sx < -80 or sy < -80 or sx > S.SCREEN_W + 80 or sy > S.SCREEN_H + 120:
            return
        sh = assets.shadow(38, 13, 95)
        surf.blit(sh, (int(sx - 19), int(sy - 5)))
        bob = math.sin(self.t * 2.6 + self.x * 0.01) * 1.4
        from . import player as player_mod
        img = player_mod.frames().base[(0, int(self.t * 4) % 4)]
        ax, ay = 32, 46
        tinted = assets.tint(img, self.tint, mult=True)
        surf.blit(tinted, (int(sx - ax), int(sy - ay + bob)))

        tag_y = int(sy - ay - 14)
        W.text(surf, self.name, (int(sx), tag_y), 18, S.C_GOLD, "midbottom")

        # Indicador de misión disponible (!) o lista (?)
        if quests is not None:
            qid = self.quest_id
            if qid not in quests.completed:
                if quests.is_ready(qid):
                    W.text(surf, "?", (int(sx), tag_y - 20), 26, (90, 245, 130), "midbottom")
                elif qid not in quests.active:
                    W.text(surf, "!", (int(sx), tag_y - 20), 26, S.C_GOLD, "midbottom")


def build_world_npcs(overworld):
    """Genera los NPCs en aldeas y puntos de interés sobre terreno firme."""
    npcs = []
    for spec in NPC_DEFS:
        ox, oy = spec["offset"]
        tx, ty = int(ox // TS), int(oy // TS)
        # Buscar casilla transitable cercana si cayó en agua o montaña
        best_x, best_y = ox, oy
        found = False
        for r in range(0, 12):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if overworld.tile(tx + dx, ty + dy) in (T.GRASS, T.SAND, T.SNOW):
                        best_x = (tx + dx + 0.5) * TS
                        best_y = (ty + dy + 0.5) * TS
                        found = True
                        break
                if found:
                    break
            if found:
                break
        npcs.append(NPC(spec, best_x, best_y))
    return npcs
