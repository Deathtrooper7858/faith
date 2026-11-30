"""Aldeas, castillos, ciudades y NPCs con aspecto único y sin colisiones."""
import math
import pygame

from .. import settings as S
from ..ui import widgets as W
from ..world import terrain as T
from . import drops as _drops  # noqa: F401

TS = S.TILE

NPC_DEFS = [
    {"id": "guide", "name": "Aldeano Guía", "role": "Aldea del Refugio", "quest": "gather_wood",
     "offset": (192, -128), "greeting": "¡Bienvenido a la Aldea! Necesitamos madera para reforzarla."},
    {"id": "smith", "name": "Herrero", "role": "Aldea del Refugio", "quest": "stone_tools",
     "offset": (272, -128), "greeting": "La fragua de la aldea necesita piedra buena. ¿Puedes ayudar?"},
    {"id": "hunter", "name": "Cazador", "role": "Puesto de Cazadores", "quest": "hunt_skeletons",
     "offset": (-420, 260), "greeting": "Los no-muertos acechan al caer el sol. Mantente alerta."},
    {"id": "miner", "name": "Minero", "role": "Castillo de Piedra", "quest": "cave_iron",
     "offset": (640, 420), "greeting": "Este castillo protege las minas. Trae hierro de las cuevas."},
    {"id": "healer", "name": "Curandero", "role": "Ciudad del Santuario", "quest": "alchemist_herbs",
     "offset": (-540, -380), "greeting": "En nuestra ciudad preparamos suministros con fibras vegetales."},
]

SETTLEMENT_BLUEPRINTS = [
    {
        "name": "Aldea del Refugio",
        "kind": "Aldea",
        "offset": (224, -128),
        "rx": 3, "ry": 3,
        "wall": "fence",
        "stations": [(-2, -2, "crafting_table"), (2, -2, "bed"), (2, 1, "chest"), (-2, 1, "torch"), (2, 2, "torch")],
    },
    {
        "name": "Castillo de Piedra",
        "kind": "Castillo",
        "offset": (640, 420),
        "rx": 4, "ry": 4,
        "wall": "stone_wall",
        "stations": [(-2, -2, "oven"), (2, -2, "chest"), (0, -2, "crafting_table"), (-3, -3, "torch"), (3, -3, "torch"), (-3, 3, "torch"), (3, 3, "torch")],
    },
    {
        "name": "Ciudad del Santuario",
        "kind": "Ciudad",
        "offset": (-540, -380),
        "rx": 4, "ry": 3,
        "wall": "wood_wall",
        "stations": [(-2, -1, "crafting_table"), (2, -1, "oven"), (-2, 1, "bed"), (2, 1, "chest"), (-3, -2, "torch"), (3, -2, "torch")],
    },
    {
        "name": "Puesto de Cazadores",
        "kind": "Campamento",
        "offset": (-420, 260),
        "rx": 2, "ry": 2,
        "wall": "fence",
        "stations": [(-1, -1, "chest"), (1, -1, "torch"), (1, 1, "bed")],
    },
]

_NPC_SPRITES = {}


def _build_npc_sprite(npc_id):
    """Genera un sprite 64x64 único para cada rol de NPC (distinto al jugador)."""
    if npc_id in _NPC_SPRITES:
        return _NPC_SPRITES[npc_id]
    s = pygame.Surface((64, 64), pygame.SRCALPHA)
    skin = (238, 198, 162)
    outline = (22, 20, 28)

    palettes = {
        "guide":  ((66, 152, 86),  (228, 196, 84),  "straw_hat"),
        "smith":  ((120, 74, 48),  (74, 78, 92),    "bandana"),
        "hunter": ((48, 102, 62),  (132, 88, 52),   "hood"),
        "miner":  ((58, 92, 148),  (242, 202, 62),  "helmet"),
        "healer": ((234, 238, 246), (68, 196, 118), "robe"),
    }
    body_col, acc_col, style = palettes.get(npc_id, ((130, 130, 170), (220, 200, 120), "hood"))

    # Piernas / botas
    pygame.draw.rect(s, (56, 44, 38), (24, 44, 6, 11), border_radius=2)
    pygame.draw.rect(s, (56, 44, 38), (34, 44, 6, 11), border_radius=2)

    # Torso / túnica distinta al jugador
    pygame.draw.rect(s, outline, (19, 27, 26, 20), border_radius=6)
    pygame.draw.rect(s, body_col, (21, 29, 22, 16), border_radius=5)

    # Detalle de rol en torso
    if npc_id == "smith":
        pygame.draw.rect(s, (92, 54, 32), (24, 30, 16, 14), border_radius=3)  # delantal
        pygame.draw.rect(s, (175, 185, 200), (44, 28, 8, 5))                 # martillo
        pygame.draw.rect(s, (110, 70, 42), (47, 33, 3, 12))
    elif npc_id == "healer":
        pygame.draw.rect(s, acc_col, (30, 32, 4, 10))                        # cruz curandero
        pygame.draw.rect(s, acc_col, (27, 35, 10, 4))
    elif npc_id == "guide":
        pygame.draw.line(s, (128, 84, 44), (16, 22), (16, 52), 3)            # bastón
        pygame.draw.circle(s, acc_col, (16, 21), 3)
    elif npc_id == "hunter":
        pygame.draw.line(s, (142, 96, 54), (45, 22), (48, 44), 3)            # arco a la espalda
    elif npc_id == "miner":
        pygame.draw.line(s, (170, 182, 198), (44, 26), (50, 32), 3)          # pico

    # Cabeza y ojos
    pygame.draw.circle(s, outline, (32, 20), 10)
    pygame.draw.circle(s, skin, (32, 20), 8)
    pygame.draw.rect(s, (24, 24, 34), (28, 19, 2, 3))
    pygame.draw.rect(s, (24, 24, 34), (34, 19, 2, 3))

    # Sombrero / casco / capucha
    if style == "straw_hat":
        pygame.draw.ellipse(s, acc_col, (16, 11, 32, 8))
        pygame.draw.rect(s, acc_col, (23, 5, 18, 8), border_radius=3)
    elif style == "helmet":
        pygame.draw.arc(s, acc_col, (21, 7, 22, 16), 0, math.pi, 6)
        pygame.draw.rect(s, acc_col, (22, 11, 20, 5), border_radius=2)
        pygame.draw.circle(s, (255, 250, 175), (32, 11), 3)                  # linterna frontal
    elif style == "hood":
        pygame.draw.arc(s, body_col, (20, 8, 24, 20), 0, math.pi, 5)
    elif style == "bandana":
        pygame.draw.rect(s, (180, 56, 56), (23, 11, 18, 5), border_radius=2)
    elif style == "robe":
        pygame.draw.arc(s, (210, 220, 235), (21, 8, 22, 18), 0, math.pi, 4)

    _NPC_SPRITES[npc_id] = s
    return s


class NPC:
    """Personaje no jugable con sprite único y sin colisiones."""

    def __init__(self, spec, x, y):
        self.id = spec["id"]
        self.name = spec["name"]
        self.role = spec["role"]
        self.quest_id = spec["quest"]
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
        pygame.draw.ellipse(surf, (10, 12, 18, 120), (int(sx - 15), int(sy - 5), 30, 10))
        bob = math.sin(self.t * 2.6 + self.x * 0.01) * 1.4
        img = _build_npc_sprite(self.id)
        surf.blit(img, (int(sx - 32), int(sy - 52 + bob)))

        tag_y = int(sy - 58)
        W.text(surf, self.name, (int(sx), tag_y), 18, S.C_GOLD, "midbottom")

        if quests is not None:
            qid = self.quest_id
            if qid not in quests.completed:
                if quests.is_ready(qid):
                    W.text(surf, "?", (int(sx), tag_y - 20), 26, (90, 245, 130), "midbottom")
                elif qid not in quests.active:
                    W.text(surf, "!", (int(sx), tag_y - 20), 26, S.C_GOLD, "midbottom")


def _find_dry_center(overworld, ox, oy):
    tx0, ty0 = int(ox // TS), int(oy // TS)
    for r in range(0, 14):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if overworld.tile(tx0 + dx, ty0 + dy) in (T.GRASS, T.SAND, T.SNOW):
                    return tx0 + dx, ty0 + dy
    return tx0, ty0


def _clear_area(overworld, cx_tile, cy_tile, rx, ry):
    """Elimina árboles, rocas y objetos naturales del área para evitar colisiones."""
    overworld.ensure((cx_tile + 0.5) * TS, (cy_tile + 0.5) * TS, 1, budget=25)
    bad = set()
    for dy in range(-ry - 1, ry + 2):
        for dx in range(-rx - 1, rx + 2):
            uid = (cx_tile + dx, cy_tile + dy)
            bad.add(uid)
            overworld.removed.add(uid)
    for ch in overworld.chunks.values():
        if ch.objects:
            ch.objects = [o for o in ch.objects if o.uid not in bad]


def build_world_settlements(overworld):
    """Construye aldeas, castillos y ciudades reales, y coloca NPCs sin colisiones."""
    settlements = []
    for bp in SETTLEMENT_BLUEPRINTS:
        ox, oy = bp["offset"]
        ctx, cty = _find_dry_center(overworld, ox, oy)
        rx, ry = bp["rx"], bp["ry"]
        _clear_area(overworld, ctx, cty, rx, ry)

        # Perímetro con puerta de entrada al sur
        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                on_edge = (abs(dx) == rx or abs(dy) == ry)
                if not on_edge:
                    continue
                tx, ty = ctx + dx, cty + dy
                if (tx, ty) in overworld.structs:
                    continue
                if dx == 0 and dy == ry:
                    overworld.add_structure("door", tx, ty)
                elif overworld.tile(tx, ty) in (T.GRASS, T.SAND, T.SNOW):
                    overworld.add_structure(bp["wall"], tx, ty)

        # Estaciones interiores (mesas, hornos, cofres, camas, antorchas)
        for dx, dy, kind in bp["stations"]:
            tx, ty = ctx + dx, cty + dy
            if (tx, ty) not in overworld.structs and overworld.tile(tx, ty) in (T.GRASS, T.SAND, T.SNOW):
                overworld.add_structure(kind, tx, ty)

        settlements.append({
            "name": bp["name"],
            "kind": bp["kind"],
            "tx": ctx,
            "ty": cty,
            "x": (ctx + 0.5) * TS,
            "y": (cty + 0.5) * TS,
        })

    npcs = []
    for spec in NPC_DEFS:
        ox, oy = spec["offset"]
        ntx, nty = _find_dry_center(overworld, ox, oy)
        # Buscar casilla libre sin estructuras ni objetos cerca del punto
        placed = False
        for r in range(0, 6):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    tx, ty = ntx + dx, nty + dy
                    if (tx, ty) not in overworld.structs and overworld.tile(tx, ty) in (T.GRASS, T.SAND, T.SNOW):
                        _clear_area(overworld, tx, ty, 1, 1)
                        npcs.append(NPC(spec, (tx + 0.5) * TS, (ty + 0.5) * TS))
                        placed = True
                        break
                if placed:
                    break
            if placed:
                break
        if not placed:
            npcs.append(NPC(spec, (ntx + 0.5) * TS, (nty + 0.5) * TS))

    return npcs, settlements


def build_world_npcs(overworld):
    """Compatibilidad: devuelve solo la lista de NPCs tras construir asentamientos."""
    npcs, _ = build_world_settlements(overworld)
    return npcs
