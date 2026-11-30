"""Sistema de misiones (Quests) para un jugador y multijugador por grupos."""

QUESTS = {
    "gather_wood": {
        "id": "gather_wood",
        "title": "Madera para el Refugio",
        "npc": "Guía Aldeano",
        "desc": "Recolecta 12 de madera para reforzar la aldea.",
        "kind": "gather",
        "target": "wood",
        "goal": 12,
        "rewards": [("apple", 6), ("stone-axe", 1)],
    },
    "stone_tools": {
        "id": "stone_tools",
        "title": "Herramientas de Roca",
        "npc": "Herrero",
        "desc": "Consigue 10 piedras para la fragua del campamento.",
        "kind": "gather",
        "target": "stone",
        "goal": 10,
        "rewards": [("iron-ingot", 3), ("stone-pickaxe", 1)],
    },
    "hunt_skeletons": {
        "id": "hunt_skeletons",
        "title": "Limpiar la Noche",
        "npc": "Cazador",
        "desc": "Derrota 4 criaturas hostiles en el mapa o cuevas.",
        "kind": "kill",
        "target": "any",
        "goal": 4,
        "rewards": [("bow", 1), ("arrow", 12)],
    },
    "cave_iron": {
        "id": "cave_iron",
        "title": "Secretos Subterráneos",
        "npc": "Minero",
        "desc": "Extrae 5 menas de hierro de las cuevas.",
        "kind": "gather",
        "target": "iron-ore",
        "goal": 5,
        "rewards": [("iron-sword", 1), ("torch", 6)],
    },
    "alchemist_herbs": {
        "id": "alchemist_herbs",
        "title": "Provisiones de Viaje",
        "npc": "Curandero",
        "desc": "Reúne 6 fibras vegetales para vendajes.",
        "kind": "gather",
        "target": "fiber",
        "goal": 6,
        "rewards": [("apple", 5), ("gold-ingot", 2)],
    },
}


class QuestManager:
    """Gestiona misiones activas, progreso compartido y recompensas."""

    def __init__(self):
        self.active = {}      # quest_id -> int progress
        self.completed = set()  # quest_id ya reclamadas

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
        for item_id, n in q["rewards"]:
            player.inv.add(item_id, n)
        self.active.pop(qid, None)
        self.completed.add(qid)
        return True

    def apply_remote(self, rows):
        """Fusiona progreso de misiones compartido desde Supabase (toma el máximo avance)."""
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
