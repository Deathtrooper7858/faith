"""Sistema de 15 misiones (Quests) con recompensas en Gemas, objetos y XP."""

QUESTS = {
    # ── Aldeano Guía (Aldea del Refugio) ──
    "gather_wood": {
        "id": "gather_wood", "title": "Madera para el Refugio", "npc": "Aldeano Guía",
        "desc": "Recolecta 12 de madera para reforzar la aldea.",
        "kind": "gather", "target": "wood", "goal": 12,
        "gems": 15, "xp": 60, "rewards": [("apple", 5), ("stone-axe", 1)],
    },
    "gather_fiber": {
        "id": "gather_fiber", "title": "Cuerdas y Cimientos", "npc": "Aldeano Guía",
        "desc": "Reúne 10 fibras para tejer cuerdas y techos.",
        "kind": "gather", "target": "fiber", "goal": 10,
        "gems": 18, "xp": 75, "rewards": [("bread", 3), ("torch", 4)],
    },
    "gather_apples": {
        "id": "gather_apples", "title": "Reservas de Invierno", "npc": "Aldeano Guía",
        "desc": "Consigue 8 manzanas para la despensa común.",
        "kind": "gather", "target": "apple", "goal": 8,
        "gems": 20, "xp": 85, "rewards": [("health-potion", 1), ("energy-elixir", 1)],
    },

    # ── Herrero (Aldea del Refugio) ──
    "stone_tools": {
        "id": "stone_tools", "title": "Herramientas de Roca", "npc": "Herrero",
        "desc": "Consigue 10 piedras para la fragua del campamento.",
        "kind": "gather", "target": "stone", "goal": 10,
        "gems": 20, "xp": 80, "rewards": [("iron-ingot", 3), ("stone-pickaxe", 1)],
    },
    "forge_coal": {
        "id": "forge_coal", "title": "Fuego en la Fragua", "npc": "Herrero",
        "desc": "Extrae 8 unidades de carbón para avivar el horno.",
        "kind": "gather", "target": "coal", "goal": 8,
        "gems": 25, "xp": 100, "rewards": [("iron-ingot", 4), ("torch", 6)],
    },
    "steel_mastery": {
        "id": "steel_mastery", "title": "Temple de Acero", "npc": "Herrero",
        "desc": "Reúne 6 lingotes de hierro para forjar armas.",
        "kind": "gather", "target": "iron-ingot", "goal": 6,
        "gems": 45, "xp": 160, "rewards": [("steel-sword", 1)],
    },

    # ── Cazador (Puesto de Cazadores) ──
    "hunt_skeletons": {
        "id": "hunt_skeletons", "title": "Limpiar la Noche", "npc": "Cazador",
        "desc": "Derrota 4 criaturas hostiles en el mapa o cuevas.",
        "kind": "kill", "target": "any", "goal": 4,
        "gems": 25, "xp": 110, "rewards": [("bow", 1), ("arrow", 12)],
    },
    "collect_bones": {
        "id": "collect_bones", "title": "Trofeos de Hueso", "npc": "Cazador",
        "desc": "Consigue 6 huesos de no-muertos.",
        "kind": "gather", "target": "bone", "goal": 6,
        "gems": 28, "xp": 120, "rewards": [("arrow", 16), ("bread", 2)],
    },
    "slayer_trial": {
        "id": "slayer_trial", "title": "Guardián del Alba", "npc": "Cazador",
        "desc": "Derrota 10 enemigos para proteger los asentamientos.",
        "kind": "kill", "target": "any", "goal": 10,
        "gems": 60, "xp": 220, "rewards": [("katana", 1), ("health-potion", 2)],
    },

    # ── Minero (Castillo de Piedra) ──
    "cave_iron": {
        "id": "cave_iron", "title": "Secretos Subterráneos", "npc": "Minero",
        "desc": "Extrae 5 menas de hierro de las cuevas.",
        "kind": "gather", "target": "iron-ore", "goal": 5,
        "gems": 30, "xp": 130, "rewards": [("iron-sword", 1), ("torch", 6)],
    },
    "gold_vein": {
        "id": "gold_vein", "title": "Veta Dorada", "npc": "Minero",
        "desc": "Encuentra 3 menas de oro en las profundidades.",
        "kind": "gather", "target": "gold-ore", "goal": 3,
        "gems": 50, "xp": 180, "rewards": [("gold-pickaxe", 1), ("energy-elixir", 2)],
    },
    "deep_expedition": {
        "id": "deep_expedition", "title": "Expedición al Abismo", "npc": "Minero",
        "desc": "Consigue 12 menas de hierro para reforzar el castillo.",
        "kind": "gather", "target": "iron-ore", "goal": 12,
        "gems": 70, "xp": 250, "rewards": [("amulet", 1), ("health-potion", 2)],
    },

    # ── Curandero (Ciudad del Santuario) ──
    "alchemist_herbs": {
        "id": "alchemist_herbs", "title": "Provisiones de Viaje", "npc": "Curandero",
        "desc": "Reúne 6 fibras vegetales para vendajes.",
        "kind": "gather", "target": "fiber", "goal": 6,
        "gems": 22, "xp": 90, "rewards": [("health-potion", 1), ("apple", 4)],
    },
    "rose_essence": {
        "id": "rose_essence", "title": "Esencia Carmesí", "npc": "Curandero",
        "desc": "Recolecta 4 rosas silvestres para elixires.",
        "kind": "gather", "target": "rose", "goal": 4,
        "gems": 32, "xp": 135, "rewards": [("health-potion", 2), ("energy-elixir", 1)],
    },
    "leather_satchels": {
        "id": "leather_satchels", "title": "Alforjas de Explorador", "npc": "Curandero",
        "desc": "Consigue 5 piezas de cuero para la caravana.",
        "kind": "gather", "target": "leather", "goal": 5,
        "gems": 40, "xp": 150, "rewards": [("amulet", 1), ("bread", 4)],
    },
}


class QuestManager:
    """Gestiona las 15 misiones activas, progreso compartido y recompensas."""

    def __init__(self):
        self.active = {}
        self.completed = set()

    def accept(self, qid):
        if qid in QUESTS and qid not in self.completed and qid not in self.active:
            self.active[qid] = 0
            return True
        return False

    def is_ready(self, qid):
        q = QUESTS.get(qid)
        return bool(q and qid in self.active and self.active[qid] >= q["goal"])

    def on_item_gained(self, item_id, count=1):
        changed = []
        for qid, prog in list(self.active.items()):
            q = QUESTS[qid]
            if q["kind"] == "gather" and q["target"] == item_id and prog < q["goal"]:
                self.active[qid] = min(q["goal"], prog + int(count))
                changed.append(qid)
        return changed

    def on_kill(self, kind="any"):
        changed = []
        for qid, prog in list(self.active.items()):
            q = QUESTS[qid]
            if q["kind"] == "kill" and q["target"] in ("any", kind) and prog < q["goal"]:
                self.active[qid] = min(q["goal"], prog + 1)
                changed.append(qid)
        return changed

    def claim(self, qid, player):
        if not self.is_ready(qid):
            return False
        q = QUESTS[qid]
        if q.get("gems", 0) > 0:
            player.inv.add("gem", q["gems"])
        for item_id, n in q["rewards"]:
            player.inv.add(item_id, n)
        if q.get("xp", 0) > 0 and hasattr(player, "gain_xp"):
            player.gain_xp(q["xp"])
        self.active.pop(qid, None)
        self.completed.add(qid)
        return True

    def apply_remote(self, rows):
        for row in (rows or []):
            qid = row.get("quest_id")
            if qid not in QUESTS:
                continue
            status = row.get("status", "active")
            prog = int(row.get("progress", 0))
            if status == "completed":
                self.active.pop(qid, None)
                self.completed.add(qid)
            elif qid not in self.completed:
                cur = self.active.get(qid, 0)
                self.active[qid] = max(cur, min(QUESTS[qid]["goal"], prog))

    def to_json(self):
        return {"active": dict(self.active), "completed": sorted(self.completed)}

    def load_json(self, d):
        if not isinstance(d, dict):
            return
        self.active = {k: int(v) for k, v in d.get("active", {}).items() if k in QUESTS}
        self.completed = {k for k in d.get("completed", []) if k in QUESTS}
