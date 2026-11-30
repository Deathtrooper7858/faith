"""Aldeas, castillos, ciudades y NPCs con aspecto único y sin colisiones."""
import math
import pygame

from .. import settings as S
from ..ui import widgets as W
from ..world import terrain as T
from . import drops as _drops  # noqa: F401

TS = S.TILE

NPC_DEFS = [
    {"id": "guide", "name": "Aldeano Guía", "role": "Aldea del Refugio",
     "quests": ["gather_wood", "gather_fiber", "gather_apples"],
     "shop": [("apple", 2, 4), ("bread", 1, 8), ("torch", 2, 5)],
     "offset": (400, -288), "greeting": "¡Bienvenido a la Aldea! Necesitamos madera para reforzarla."},
    {"id": "smith", "name": "Herrero", "role": "Aldea del Refugio",
     "quests": ["stone_tools", "forge_coal", "steel_mastery"],
     "shop": [("stone-pickaxe", 1, 14), ("iron-ingot", 1, 10), ("arrow", 6, 8)],
     "offset": (480, -288), "greeting": "La fragua de la aldea necesita piedra buena. ¿Puedes ayudar?"},
    {"id": "hunter", "name": "Cazador", "role": "Puesto de Cazadores",
     "quests": ["hunt_skeletons", "collect_bones", "slayer_trial"],
     "shop": [("cooked-meat", 1, 7), ("arrow", 8, 9), ("energy-elixir", 1, 12)],
     "offset": (-1056, 912), "greeting": "Los no-muertos acechan al caer el sol. Mantente alerta."},
    {"id": "miner", "name": "Minero", "role": "Castillo de Piedra",
     "quests": ["cave_iron", "gold_vein", "deep_expedition"],
     "shop": [("torch", 4, 6), ("coal", 3, 7), ("iron-pickaxe", 1, 24)],
     "offset": (1536, 864), "greeting": "Este castillo protege las minas. Trae hierro de las cuevas."},
    {"id": "healer", "name": "Curandero", "role": "Ciudad del Santuario",
     "quests": ["alchemist_herbs", "rose_essence", "leather_satchels"],
     "shop": [("health-potion", 1, 15), ("energy-elixir", 1, 12), ("bwater", 1, 6)],
     "offset": (-1440, -960), "greeting": "En nuestra ciudad preparamos suministros con fibras vegetales."},
]

SETTLEMENT_BLUEPRINTS = [
    {
        "name": "Aldea del Refugio",
        "kind": "Aldea",
        "offset": (432, -288),
        "rx": 3, "ry": 3,
        "wall": "fence",
        "stations": [(-2, -2, "crafting_table"), (2, -2, "bed"), (2, 1, "chest"), (-2, 1, "torch"), (2, 2, "torch")],
    },
    {
        "name": "Castillo de Piedra",
        "kind": "Castillo",
        "offset": (1536, 864),
        "rx": 4, "ry": 4,
        "wall": "stone_wall",
        "stations": [(-2, -2, "oven"), (2, -2, "chest"), (0, -2, "crafting_table"), (-3, -3, "torch"), (3, -3, "torch"), (-3, 3, "torch"), (3, 3, "torch")],
    },
    {
        "name": "Ciudad del Santuario",
        "kind": "Ciudad",
        "offset": (-1440, -960),
        "rx": 4, "ry": 3,
        "wall": "wood_wall",
        "stations": [(-2, -1, "crafting_table"), (2, -1, "oven"), (-2, 1, "bed"), (2, 1, "chest"), (-3, -2, "torch"), (3, -2, "torch")],
    },
    {
        "name": "Puesto de Cazadores",
        "kind": "Campamento",
        "offset": (-1056, 912),
        "rx": 2, "ry": 2,
        "wall": "fence",
        "stations": [(-1, -1, "chest"), (1, -1, "torch"), (1, 1, "bed")],
    },
]

_NPC_SPRITES = {}


def _build_npc_sprite(npc_id, frame=0):
    """Genera sprites 64x64 animados (2 fotogramas) únicos para cada rol de NPC."""
    key = (npc_id, frame % 2)
    if key in _NPC_SPRITES:
        return _NPC_SPRITES[key]
    s = pygame.Surface((64, 64), pygame.SRCALPHA)
    skin = (238, 198, 162)
    skin_sh = (212, 166, 132)
    outline = (22, 20, 28)
    dy = 1 if (frame % 2 == 1) else 0

    palettes = {
        "guide":  ((66, 152, 86),  (44, 108, 60),  (228, 196, 84),  "straw_hat"),
        "smith":  ((120, 74, 48),  (84, 50, 32),   (74, 78, 92),    "bandana"),
        "hunter": ((48, 102, 62),  (32, 72, 44),   (132, 88, 52),   "hood"),
        "miner":  ((58, 92, 148),  (38, 64, 108),  (242, 202, 62),  "helmet"),
        "healer": ((234, 238, 246), (192, 200, 218), (68, 196, 118), "robe"),
    }
    body_col, shade_col, acc_col, style = palettes.get(
        npc_id, ((130, 130, 170), (96, 96, 136), (220, 200, 120), "hood")
    )

    # Capa trasera
    pygame.draw.rect(s, shade_col, (17, 29 + dy, 30, 18), border_radius=6)

    # Piernas / botas
    pygame.draw.rect(s, (46, 36, 30), (23, 45, 7, 11), border_radius=2)
    pygame.draw.rect(s, (46, 36, 30), (34, 45, 7, 11), border_radius=2)

    # Torso y cinturón con sombreado
    pygame.draw.rect(s, outline, (19, 27 + dy, 26, 20), border_radius=6)
    pygame.draw.rect(s, body_col, (21, 29 + dy, 22, 16), border_radius=5)
    pygame.draw.rect(s, (72, 50, 34), (21, 39 + dy, 22, 3))
    pygame.draw.rect(s, (220, 192, 92), (30, 39 + dy, 4, 3))

    # Detalle de rol en torso / herramienta animada
    arm_dy = -1 if dy else 0
    if npc_id == "smith":
        pygame.draw.rect(s, (92, 54, 32), (24, 30 + dy, 16, 14), border_radius=3)
        pygame.draw.rect(s, (185, 196, 212), (44, 27 + arm_dy, 9, 5), border_radius=1)
        pygame.draw.rect(s, (110, 70, 42), (47, 32 + arm_dy, 3, 12))
    elif npc_id == "healer":
        pygame.draw.rect(s, acc_col, (30, 31 + dy, 4, 9))
        pygame.draw.rect(s, acc_col, (27, 34 + dy, 10, 3))
    elif npc_id == "guide":
        pygame.draw.line(s, (128, 84, 44), (16, 21 + arm_dy), (16, 53), 3)
        pygame.draw.circle(s, acc_col, (16, 20 + arm_dy), 4)
    elif npc_id == "hunter":
        pygame.draw.line(s, (142, 96, 54), (45, 22 + arm_dy), (48, 44), 3)
        pygame.draw.line(s, (220, 220, 230), (45, 23 + arm_dy), (48, 43), 1)
    elif npc_id == "miner":
        pygame.draw.line(s, (170, 182, 198), (44, 26 + arm_dy), (51, 32 + arm_dy), 3)
        pygame.draw.line(s, (118, 76, 44), (47, 29 + arm_dy), (47, 45), 2)

    # Cabeza con sombreado y ojos
    pygame.draw.circle(s, outline, (32, 20 + dy), 10)
    pygame.draw.circle(s, skin, (32, 20 + dy), 8)
    pygame.draw.arc(s, skin_sh, (24, 14 + dy, 16, 14), math.pi, math.tau, 2)
    pygame.draw.rect(s, (24, 24, 34), (28, 19 + dy, 2, 3))
    pygame.draw.rect(s, (24, 24, 34), (34, 19 + dy, 2, 3))

    # Sombrero / casco / capucha
    if style == "straw_hat":
        pygame.draw.ellipse(s, acc_col, (15, 11 + dy, 34, 8))
        pygame.draw.rect(s, acc_col, (23, 5 + dy, 18, 8), border_radius=3)
        pygame.draw.rect(s, (186, 82, 64), (23, 10 + dy, 18, 2))
    elif style == "helmet":
        pygame.draw.arc(s, acc_col, (21, 7 + dy, 22, 16), 0, math.pi, 6)
        pygame.draw.rect(s, acc_col, (22, 11 + dy, 20, 5), border_radius=2)
        pygame.draw.circle(s, (255, 250, 175), (32, 11 + dy), 3)
    elif style == "hood":
        pygame.draw.arc(s, body_col, (20, 8 + dy, 24, 20), 0, math.pi, 5)
    elif style == "bandana":
        pygame.draw.rect(s, (186, 54, 54), (23, 11 + dy, 18, 5), border_radius=2)
    elif style == "robe":
        pygame.draw.arc(s, (210, 220, 235), (21, 8 + dy, 22, 18), 0, math.pi, 4)

    _NPC_SPRITES[key] = s
    return s


class NPC:
    """Personaje no jugable con sprite único y sin colisiones."""

    def __init__(self, spec, x, y):
        self.id = spec["id"]
        self.name = spec["name"]
        self.role = spec["role"]
        self.quests = list(spec.get("quests") or [])
        self.quest_id = self.quests[0] if self.quests else spec.get("quest", "")
        self.shop = list(spec.get("shop") or [])
        self.greeting = spec["greeting"]
        self.x = float(x)
        self.y = float(y)
        self.t = 0.0

    def current_quest(self, qm):
        """Devuelve la primera misión no completada de la cadena del NPC."""
        for qid in self.quests:
            if qid not in qm.completed:
                return qid
        return self.quests[-1] if self.quests else self.quest_id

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
        img = _build_npc_sprite(self.id, int(self.t * 2.2) % 2)
        surf.blit(img, (int(sx - 32), int(sy - 52 + bob)))

        tag_y = int(sy - 58)
        W.text(surf, self.name, (int(sx), tag_y), 18, S.C_GOLD, "midbottom")

        if quests is not None:
            qid = self.current_quest(quests)
            if qid and qid not in quests.completed:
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
    x0 = (cx_tile - rx - 1) * TS
    y0 = (cy_tile - ry - 1) * TS
    x1 = (cx_tile + rx + 2) * TS
    y1 = (cy_tile + ry + 2) * TS
    if hasattr(overworld, "no_spawn_rects"):
        overworld.no_spawn_rects.append((x0, y0, x1, y1))
    overworld.ensure((cx_tile + 0.5) * TS, (cy_tile + 0.5) * TS, 2, budget=25)
    for ch in overworld.chunks.values():
        if ch.objects:
            kept = []
            for o in ch.objects:
                if x0 <= o.x <= x1 and y0 <= o.y <= y1:
                    overworld.removed.add(o.uid)
                else:
                    kept.append(o)
            ch.objects = kept


def build_world_settlements(overworld):
    """Construye aldeas, castillos y ciudades reales, y coloca NPCs sin colisiones."""
    # Despejar el punto de aparición del jugador (0, 0) para que nunca quede atascado
    _clear_area(overworld, 0, 0, 2, 2)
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
                if (abs(tx) <= 2 and abs(ty) <= 2) or (tx, ty) in overworld.structs:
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
