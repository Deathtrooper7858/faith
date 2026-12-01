"""Sesión multijugador y sincronización de estado en tiempo real con Supabase."""
import json
import math
import time
import pygame

from .. import assets, items, settings as S
from ..entities.drops import ItemDrop
from ..ui import widgets as W
from ..world.structures import Structure
from .realtime import RealtimeClient
from .supabase_client import SupabaseRestClient


def level_loc_key(level):
    """Devuelve la clave de ubicación ('overworld' o 'tx,ty' para cuevas)."""
    if level and getattr(level, "is_cave", False) and getattr(level, "door_tile", None):
        dt = level.door_tile
        return f"{dt[0]},{dt[1]}"
    return "overworld"


class RemotePlayer:
    """Representación interpolada de otro jugador conectado en la misma sala."""

    def __init__(self, data):
        self.player_id = str(data["player_id"])
        self.nickname = str(data.get("nickname") or "Jugador")[:18]
        self.x = float(data.get("x", 0.0))
        self.y = float(data.get("y", 0.0))
        self.tx = self.x
        self.ty = self.y
        self.vx = float(data.get("vx", 0.0))
        self.vy = float(data.get("vy", 0.0))
        self._pkt_age = 9.9
        self.fx = float(data.get("facing_x", 0.0))
        self.fy = float(data.get("facing_y", 1.0))
        self.level_loc = str(data.get("level_loc") or "overworld")
        self.hp = float(data.get("hp", 100.0))
        self.max_hp = float(data.get("max_hp", 100.0))
        self.held_item = data.get("held_item")
        self.swinging = bool(data.get("swinging", False))
        self.dead = bool(data.get("dead", False))
        self.anim_t = 0.0
        self.moving = False

    @property
    def sort_y(self):
        return self.y

    def apply_snapshot(self, data):
        self.nickname = str(data.get("nickname") or self.nickname)[:18]
        nx = float(data.get("x", self.tx))
        ny = float(data.get("y", self.ty))
        self.vx = float(data.get("vx", 0.0))
        self.vy = float(data.get("vy", 0.0))
        self._pkt_age = 0.0
        self.moving = (math.hypot(self.vx, self.vy) > 4.0) or (math.hypot(nx - self.tx, ny - self.ty) > 1.5)
        self.tx = nx
        self.ty = ny
        # Teletransporte instantáneo si está muy lejos (ej. cambio de nivel/reaparición)
        if math.hypot(self.tx - self.x, self.ty - self.y) > 420:
            self.x, self.y = self.tx, self.ty
        self.fx = float(data.get("facing_x", self.fx))
        self.fy = float(data.get("facing_y", self.fy))
        self.level_loc = str(data.get("level_loc") or "overworld")
        self.hp = float(data.get("hp", self.hp))
        self.max_hp = float(data.get("max_hp", self.max_hp))
        self.held_item = data.get("held_item")
        self.swinging = bool(data.get("swinging", False))
        self.dead = bool(data.get("dead", False))

    def update(self, dt):
        # Predicción de movimiento (dead reckoning) + suavizado a 60 FPS
        if self._pkt_age < 0.35:
            self.tx += self.vx * dt
            self.ty += self.vy * dt
        self._pkt_age = min(10.0, self._pkt_age + dt)
        k = 1.0 - math.exp(-dt * 20.0)
        dx = self.tx - self.x
        dy = self.ty - self.y
        self.x += dx * k
        self.y += dy * k
        self.moving = (abs(dx) > 0.6 or abs(dy) > 0.6 or (self._pkt_age < 0.35 and math.hypot(self.vx, self.vy) > 4.0))
        if self.moving:
            self.anim_t += dt

    def draw(self, surf, cx, cy):
        if self.dead:
            return
        sx, sy = self.x - cx, self.y - cy
        if sx < -80 or sy < -80 or sx > S.SCREEN_W + 80 or sy > S.SCREEN_H + 120:
            return
        sh = assets.shadow(38, 13, 95)
        surf.blit(sh, (int(sx - 19), int(sy - 5)))
        bob = abs(math.sin(self.anim_t * 11)) * 2.5 if self.moving else 0.0
        from ..entities import player as player_mod
        dname = player_mod.facing_name(self.fx, self.fy)
        base_row = {"down": 0, "side": 1, "up": 2}[dname]
        row = base_row + (3 if self.moving else 0)
        col = int(self.anim_t * (10 if self.moving else 5)) % 6
        img = player_mod.frames().base.get((row, col)) or player_mod.frames().base[(0, 0)]
        ax, ay = 32, 46
        if dname == "side" and self.fx < 0:
            img = assets.flipx(img)
        surf.blit(img, (int(sx - ax), int(sy - ay + bob)))
        if self.held_item:
            try:
                ic = items.icon(self.held_item, 24)
                ox = self.fx * 14
                oy = -22 + self.fy * 4
                if self.swinging:
                    oy -= 5
                surf.blit(ic, (int(sx + ox - 12), int(sy + oy)))
            except Exception:
                pass
        # Nombre y barra de vida del jugador remoto
        tag_y = int(sy - ay - 16)
        W.text(surf, self.nickname, (int(sx), tag_y), 18, (180, 235, 255), "midbottom")
        if self.hp < self.max_hp:
            W.bar(surf, int(sx - 20), tag_y + 2, 40, 4, self.hp / max(1.0, self.max_hp), (90, 220, 120))


class MultiplayerSession:
    """Coordina la sincronización delta no bloqueante con Supabase."""

    REALTIME_SEND_INTERVAL = 0.04
    PLAYER_SYNC_INTERVAL = 2.00
    PLAYER_FALLBACK_INTERVAL = 0.28
    WORLD_POLL_INTERVAL = 2.50
    CHAT_POLL_INTERVAL = 2.00
    DELTA_CHECK_INTERVAL = 0.50
    ROOM_ELAPSED_INTERVAL = 12.0

    def __init__(self, client: SupabaseRestClient, room: dict, player_id: str, nickname: str):
        self.client = client
        self.room = room
        self.room_id = room["id"]
        self.player_id = player_id
        self.nickname = nickname
        self.remote_players = {}
        self.chat_messages = []
        self.my_party = None
        self.party_members = []
        self.all_parties = []
        self.trades = []

        self._player_timer = 0.0
        self._world_timer = 0.0
        self._chat_timer = 0.0
        self._party_timer = 0.0
        self._delta_timer = 0.0
        self._elapsed_timer = 0.0
        self._player_future = None
        self._poll_future = None
        self._world_future = None
        self._chat_future = None
        self._party_future = None
        self._trade_future = None
        self._last_sent_sig = None
        self._heartbeat_t = 0.0
        self._delta_future = None
        self.realtime = RealtimeClient(client.url, client.key, self.room_id, access_token=getattr(client, "access_token", "") or "")
        self._rt_timer = 0.0
        self._rt_prev_pos = None
        self._rt_last_sig = None
        self._rt_hb = 0.0
        self._mob_timer = 0.0
        self._time_timer = 0.0
        self._remote_mobs = {}      # net_id -> Mob

        # Caché por nivel para enviar únicamente deltas
        self._synced_removed = {}   # loc -> set[(tx, ty)]
        self._synced_structs = {}   # loc -> dict[(tx, ty)] -> json_str
        self._base_sigs = {}        # loc -> dict[(tx, ty)] -> json_str (aldeas/castillos base)
        self._drop_ids = {}         # id(ItemDrop) -> remote uuid
        self._remote_drops = {}     # remote uuid -> ItemDrop
        self._loaded_locs = set()
        self.status_text = "Conectado"
        self.last_error = ""

    def seed_initial_structs(self, level):
        """Registra las estructuras base de aldeas/castillos para no re-subirlas ni borrarlas."""
        loc = level_loc_key(level)
        base = self._base_sigs.setdefault(loc, {})
        for key, st in level.structs.items():
            base[key] = json.dumps(st.to_json(), sort_keys=True, separators=(",", ":"))

    def active_remotes(self, level):
        loc = level_loc_key(level)
        return [rp for rp in self.remote_players.values() if rp.level_loc == loc]

    def load_initial_state(self, game):
        """Carga estado del jugador y del mundo actual al entrar a la sala."""
        self.client.check_nickname_available(self.room_id, self.player_id, self.nickname)
        loc = level_loc_key(game.level)
        saved_player = self.client.fetch_my_player(self.room_id, self.player_id)
        if saved_player:
            p = game.player
            p.x = float(saved_player.get("x", p.x))
            p.y = float(saved_player.get("y", p.y))
            p.hp = float(saved_player.get("hp", p.hp))
            p.food = float(saved_player.get("hunger", p.food))
            p.thirst = float(saved_player.get("thirst", p.thirst))
            p.stamina = float(saved_player.get("stamina", p.stamina))
            inv_data = saved_player.get("inventory")
            if isinstance(inv_data, dict):
                p.inv.load_json(inv_data)
            saved_loc = str(saved_player.get("level_loc") or "overworld")
            if saved_loc != "overworld" and "," in saved_loc:
                try:
                    tx, ty = (int(v) for v in saved_loc.split(",", 1))
                    key = (tx, ty)
                    game.level = game.caves.get(key) or game._make_cave(key)
                    loc = level_loc_key(game.level)
                except ValueError:
                    pass
        snap = self.client.fetch_world_level(self.room_id, loc)
        self._apply_world_snapshot(game.level, loc, snap)
        self._loaded_locs.add(loc)
        # Registrar jugador como online inmediatamente
        self.client.upsert_player(self.room_id, self._serialize_player(game))

    async def load_initial_state_async(self, game):
        """Carga asíncrona del estado inicial en Web/APK para entrar al mundo al instante."""
        try:
            loc = level_loc_key(game.level)
            rid = self.room_id
            pid = self.player_id
            import urllib.parse
            rq = f"select=*&room_id=eq.{urllib.parse.quote(str(rid))}&player_id=eq.{urllib.parse.quote(str(pid))}&limit=1"
            rows = (await self.client._request_async("GET", "room_players", rq)) or []
            saved_player = rows[0] if rows else None
            if saved_player and game.player:
                p = game.player
                p.x = float(saved_player.get("x", p.x))
                p.y = float(saved_player.get("y", p.y))
                p.hp = float(saved_player.get("hp", p.hp))
                p.food = float(saved_player.get("hunger", p.food))
                p.thirst = float(saved_player.get("thirst", p.thirst))
                p.stamina = float(saved_player.get("stamina", p.stamina))
                inv_data = saved_player.get("inventory")
                if isinstance(inv_data, dict):
                    p.inv.load_json(inv_data)
            snap = await self.client.fetch_world_level_async(rid, loc)
            self._apply_world_snapshot(game.level, loc, snap)
            self._loaded_locs.add(loc)
            await self.client.upsert_player_async(rid, self._serialize_player(game))
        except Exception as ex:
            self.last_error = str(ex)

    def ensure_level_loaded(self, level):
        """Descarga el estado compartido al entrar a una cueva o volver al exterior."""
        loc = level_loc_key(level)
        if loc in self._loaded_locs:
            return
        self._loaded_locs.add(loc)
        if getattr(self.client, "_is_web", False):
            async def _coro(lv=level, l=loc):
                try:
                    snap = await self.client.fetch_world_level_async(self.room_id, l)
                    self._apply_world_snapshot(lv, l, snap)
                except Exception as ex:
                    self.last_error = str(ex)
            self.client.submit(_coro)
        else:
            self.client.submit(self._fetch_and_apply_async, level, loc)

    def _fetch_and_apply_async(self, level, loc):
        try:
            snap = self.client.fetch_world_level(self.room_id, loc)
            self._apply_world_snapshot(level, loc, snap)
        except Exception as ex:
            self.last_error = str(ex)

    def _serialize_player(self, game):
        p = game.player
        return {
            "player_id": self.player_id,
            "nickname": self.nickname,
            "x": round(p.x, 1),
            "y": round(p.y, 1),
            "facing_x": round(p.fx, 2),
            "facing_y": round(p.fy, 2),
            "level_loc": level_loc_key(game.level),
            "hp": round(p.hp, 1),
            "max_hp": round(getattr(p, "max_hp", S.MAX_HEALTH), 1),
            "hunger": round(p.food, 1),
            "thirst": round(p.thirst, 1),
            "stamina": round(p.stamina, 1),
            "inventory": p.inv.to_json(),
            "armor": {},
            "held_item": p.inv.held_id(),
            "swinging": p.swing_t > 0,
            "dead": bool(p.dead),
        }

    def _apply_world_snapshot(self, level, loc, snap):
        if not snap:
            return
        # 1. Nodos recolectados/removidos
        rem_set = self._synced_removed.setdefault(loc, set())
        newly_removed = set()
        for row in snap.get("removed", ()):
            uid = (int(row["tx"]), int(row["ty"]))
            rem_set.add(uid)
            if uid not in level.removed:
                level.removed.add(uid)
                newly_removed.add(uid)
        if newly_removed:
            for ch in level.chunks.values():
                if ch.objects:
                    ch.objects = [o for o in ch.objects if o.uid not in newly_removed]

        # 2. Estructuras compartidas
        st_cache = self._synced_structs.setdefault(loc, {})
        remote_keys = set()
        for row in snap.get("structs", ()):
            key = (int(row["tx"]), int(row["ty"]))
            remote_keys.add(key)
            sdata = row.get("data") or {}
            if not isinstance(sdata, dict):
                continue
            raw_sig = json.dumps(sdata, sort_keys=True, separators=(",", ":"))
            if st_cache.get(key) == raw_sig:
                continue
            st_cache[key] = raw_sig
            existing = level.structs.get(key)
            if existing is None:
                st = Structure.from_json(sdata)
                level.structs[key] = st
            else:
                # Actualizar estado interno (cofre, horno, puerta)
                fresh = Structure.from_json(sdata)
                existing.items = fresh.items
                existing.open = fresh.open
                existing.fuel = fresh.fuel
                existing.cook_t = fresh.cook_t

        # Eliminar estructuras borradas remotamente que ya estaban sincronizadas
        for key in list(st_cache.keys()):
            if key not in remote_keys and key not in self._base_sigs.get(loc, {}):
                st_cache.pop(key, None)
                level.structs.pop(key, None)

        # 3. Drops en el suelo
        seen_drop_ids = set()
        for row in snap.get("drops", ()):
            rid = str(row["id"])
            seen_drop_ids.add(rid)
            if rid not in self._remote_drops:
                d = ItemDrop(row["item_id"], int(row["count"]), float(row["x"]), float(row["y"]), row.get("dur"), spread=0.0)
                d.z = 0.0
                d.vz = 0.0
                d.delay = 0.1
                self._remote_drops[rid] = d
                self._drop_ids[id(d)] = rid
                level.drops.append(d)

        # Eliminar drops recogidos por otros jugadores
        for rid in list(self._remote_drops.keys()):
            if rid not in seen_drop_ids:
                d = self._remote_drops.pop(rid)
                self._drop_ids.pop(id(d), None)
                d.alive = False

    def _collect_and_push_deltas(self, game):
        lv = game.level
        loc = level_loc_key(lv)

        # Nodos recién removidos localmente
        rem_cache = self._synced_removed.setdefault(loc, set())
        new_rem = [uid for uid in lv.removed if uid not in rem_cache]
        if new_rem:
            rem_cache.update(new_rem)

        # Estructuras nuevas, modificadas o eliminadas
        st_cache = self._synced_structs.setdefault(loc, {})
        to_upsert = []
        current_keys = set()
        base_sigs = self._base_sigs.get(loc, {})
        for key, st in list(lv.structs.items()):
            current_keys.add(key)
            sjson = st.to_json()
            sig = json.dumps(sjson, sort_keys=True, separators=(",", ":"))
            if base_sigs.get(key) == sig and key not in st_cache:
                continue
            if st_cache.get(key) != sig:
                st_cache[key] = sig
                to_upsert.append(sjson)

        to_delete = []
        for key in list(st_cache.keys()):
            if key not in current_keys:
                st_cache.pop(key, None)
                to_delete.append(key)

        # Drops nuevos o recogidos
        new_drops = []
        for d in lv.drops:
            if d.alive and id(d) not in self._drop_ids:
                new_drops.append(d)
        picked_drop_ids = []
        for rid, d in list(self._remote_drops.items()):
            if not d.alive:
                picked_drop_ids.append(rid)
                self._remote_drops.pop(rid, None)
                self._drop_ids.pop(id(d), None)

        if not (new_rem or to_upsert or to_delete or new_drops or picked_drop_ids):
            return

        if new_rem or to_upsert or to_delete:
            self.realtime.send_event("world_ev", {
                "loc": loc,
                "rem": [list(u) for u in new_rem[:40]],
                "ups": to_upsert[:20],
                "del": [list(k) for k in to_delete[:20]],
            })

        if self._delta_future and not self._delta_future.done():
            return

        def _worker():
            if new_rem:
                self.client.push_removed_nodes(self.room_id, loc, new_rem)
            if to_upsert:
                self.client.upsert_structures(self.room_id, loc, to_upsert, self.nickname)
            for tx, ty in to_delete:
                self.client.delete_structure(self.room_id, loc, tx, ty)
            for d in new_drops:
                created = self.client.create_drop(self.room_id, loc, d.id, d.count, d.dur, d.x, d.y)
                if created and created.get("id"):
                    rid = str(created["id"])
                    self._drop_ids[id(d)] = rid
                    self._remote_drops[rid] = d
            for rid in picked_drop_ids:
                self.client.delete_drop(rid)

        self._delta_future = self.client.submit(_worker)

    def is_host(self):
        if not self.remote_players:
            return True
        return min([self.player_id] + list(self.remote_players.keys())) == self.player_id

    def broadcast_time(self, elapsed):
        self.realtime.send_event("time", {"elapsed": round(float(elapsed), 2)})

    def send_mob_hit(self, net_id, dmg, ang, knock):
        self.realtime.send_event("mob_hit", {
            "id": str(net_id),
            "d": round(float(dmg), 1),
            "a": round(float(ang), 3),
            "k": round(float(knock), 2),
        })

    def _apply_world_ev(self, level, loc, data):
        rem_cache = self._synced_removed.setdefault(loc, set())
        newly = set()
        for u in data.get("rem", ()):
            uid = (int(u[0]), int(u[1]))
            if uid not in rem_cache:
                rem_cache.add(uid)
                newly.add(uid)
        if newly:
            level.removed.update(newly)
            for ch in getattr(level, "chunks", {}).values():
                if ch.objects:
                    ch.objects = [o for o in ch.objects if o.uid not in newly]
        st_cache = self._synced_structs.setdefault(loc, {})
        for sjson in data.get("ups", ()):
            key = (int(sjson["tx"]), int(sjson["ty"]))
            sig = json.dumps(sjson, sort_keys=True, separators=(",", ":"))
            if st_cache.get(key) != sig:
                st_cache[key] = sig
                fresh = Structure.from_json(sjson)
                existing = level.structs.get(key)
                if existing is None:
                    level.structs[key] = fresh
                else:
                    existing.items = fresh.items
                    existing.open = fresh.open
                if hasattr(level, "invalidate_chunk"):
                    level.invalidate_chunk(key[0], key[1])
        for k in data.get("del", ()):
            key = (int(k[0]), int(k[1]))
            st_cache.pop(key, None)
            if key in level.structs:
                level.structs.pop(key, None)
                if hasattr(level, "invalidate_chunk"):
                    level.invalidate_chunk(key[0], key[1])

    def _sync_remote_mobs(self, level, mlist):
        from ..entities.mobs import Mob
        seen = set()
        for item in mlist:
            nid = str(item.get("id") or "")
            if not nid:
                continue
            seen.add(nid)
            m = self._remote_mobs.get(nid)
            if m is None or m not in level.mobs:
                m = Mob(item["k"], float(item["x"]), float(item["y"]), net_id=nid)
                m.remote_managed = True
                self._remote_mobs[nid] = m
                level.mobs.append(m)
            m.remote_managed = True
            m._net_tx = float(item["x"])
            m._net_ty = float(item["y"])
            m._net_vx = float(item.get("vx", 0.0))
            m._net_vy = float(item.get("vy", 0.0))
            m._net_age = 0.0
            m.face = int(item.get("f", 1))
            m.hp = float(item.get("hp", m.hp))
            if item.get("dy") and not m.dying:
                m.dying = True
                m.death_t = 0.0
        for nid in list(self._remote_mobs.keys()):
            if nid not in seen:
                rm = self._remote_mobs.pop(nid)
                if rm in level.mobs:
                    level.mobs.remove(rm)

    def update(self, dt, game):
        host = self.is_host()
        loc = level_loc_key(game.level)
        game.level.on_mob_hit_cb = self.send_mob_hit
        game.level.remote_mob_mode = (not host and len(self.remote_players) > 0 and self.realtime.is_joined())

        # 1. Recibir paquetes WebSocket en tiempo real (25 Hz -> 60 FPS sin lag)
        for pkt in self.realtime.drain():
            pid = str(pkt.get("player_id") or "")
            if not pid or pid == self.player_id:
                continue
            rp = self.remote_players.get(pid)
            if rp is None:
                self.remote_players[pid] = RemotePlayer(pkt)
            else:
                rp.apply_snapshot(pkt)

        # 1b. Procesar eventos en tiempo real (tiempo, clima, construcciones, nodos, enemigos)
        for item in self.realtime.drain_events():
            ev = item.get("ev")
            data = item.get("data") or {}
            if ev == "time" and not host:
                he = float(data.get("elapsed", game.elapsed))
                if abs(he - game.elapsed) > 0.65:
                    game.elapsed = he
            elif ev == "world_ev" and data.get("loc") == loc:
                self._apply_world_ev(game.level, loc, data)
            elif ev == "mobs" and not host and data.get("loc") == loc:
                self._sync_remote_mobs(game.level, data.get("list") or [])
            elif ev == "mob_hit" and host:
                nid = str(data.get("id") or "")
                for m in game.level.mobs:
                    if m.net_id == nid:
                        m.hurt(float(data.get("d", 0)), float(data.get("a", 0)), game.level, game.player, float(data.get("k", 1.0)), from_remote=True)
                        break

        # 1c. Si es anfitrión, difundir reloj (1 Hz) y enemigos/animales (10 Hz)
        if host and self.remote_players:
            self._time_timer -= dt
            if self._time_timer <= 0:
                self._time_timer = 1.0
                self.broadcast_time(game.elapsed)
            self._mob_timer -= dt
            if self._mob_timer <= 0 and game.player:
                self._mob_timer = 0.10
                px, py = game.player.x, game.player.y
                near_mobs = sorted(
                    (m for m in game.level.mobs if not m.remove),
                    key=lambda m: (m.x - px) ** 2 + (m.y - py) ** 2,
                )[:28]
                mlist = [{
                    "id": m.net_id, "k": m.kind,
                    "x": round(m.x, 1), "y": round(m.y, 1),
                    "vx": round(m.vx, 1), "vy": round(m.vy, 1),
                    "f": m.face, "hp": round(m.hp, 1), "dy": 1 if m.dying else 0,
                } for m in near_mobs]
                self.realtime.send_event("mobs", {"loc": loc, "list": mlist})

        # 2. Enviar posición + velocidad por WebSocket Realtime (~18 Hz)
        self._rt_timer -= dt
        self._rt_hb += dt
        if self._rt_timer <= 0 and game.player:
            step_t = max(0.016, self.REALTIME_SEND_INTERVAL - self._rt_timer)
            self._rt_timer = self.REALTIME_SEND_INTERVAL
            p = game.player
            if self._rt_prev_pos is None:
                vx, vy = 0.0, 0.0
            else:
                vx = round((p.x - self._rt_prev_pos[0]) / step_t, 1)
                vy = round((p.y - self._rt_prev_pos[1]) / step_t, 1)
            self._rt_prev_pos = (p.x, p.y)
            rt_payload = self._serialize_player(game)
            rt_payload["vx"] = vx
            rt_payload["vy"] = vy
            rt_sig = (
                int(rt_payload["x"]), int(rt_payload["y"]),
                int(vx), int(vy),
                rt_payload["facing_x"], rt_payload["facing_y"],
                rt_payload["swinging"], rt_payload["held_item"],
                rt_payload["hp"], rt_payload["dead"], rt_payload["level_loc"],
            )
            if (rt_sig != self._rt_last_sig or self._rt_hb >= 0.8) and self.realtime.is_joined():
                self._rt_last_sig = rt_sig
                self._rt_hb = 0.0
                self.realtime.send_pos(rt_payload)

        # 3. Interpolar jugadores remotos a 60 FPS
        for rp in self.remote_players.values():
            rp.update(dt)

        # Procesar resultados de tareas en segundo plano
        if self._poll_future and self._poll_future.done():
            try:
                rows = self._poll_future.result() or []
                active_ids = set()
                for row in rows:
                    pid = str(row["player_id"])
                    if pid == self.player_id:
                        continue
                    active_ids.add(pid)
                    rp = self.remote_players.get(pid)
                    if rp is None:
                        self.remote_players[pid] = RemotePlayer(row)
                    elif rp._pkt_age >= 1.2:
                        rp.apply_snapshot(row)
                for pid in list(self.remote_players.keys()):
                    if pid not in active_ids:
                        self.remote_players.pop(pid, None)
                self.status_text = f"En línea · {len(self.remote_players) + 1} jug."
                self.last_error = ""
            except Exception as ex:
                self.status_text = "Reconectando..."
                self.last_error = str(ex)
            self._poll_future = None

        if self._world_future and self._world_future.done():
            try:
                loc, snap = self._world_future.result()
                if loc == level_loc_key(game.level):
                    self._apply_world_snapshot(game.level, loc, snap)
            except Exception as ex:
                self.last_error = str(ex)
            self._world_future = None

        if self._chat_future and self._chat_future.done():
            try:
                self.chat_messages = self._chat_future.result() or []
            except Exception as ex:
                self.last_error = str(ex)
            self._chat_future = None

        if self._party_future and self._party_future.done():
            try:
                pst, qrows = self._party_future.result()
                self.all_parties = pst.get("parties", [])
                self.party_members = pst.get("members", [])
                self.my_party = pst.get("my_party")
                if getattr(game, "quests", None):
                    game.quests.apply_remote(qrows)
            except Exception as ex:
                self.last_error = str(ex)
            self._party_future = None

        if self._trade_future and self._trade_future.done():
            try:
                trows = self._trade_future.result() or []
                self.trades = trows
                # Si una oferta nuestra fue aceptada, entregar/recibir objetos y marcarla claimed
                for tr in trows:
                    if tr.get("from_player_id") == self.player_id and tr.get("status") == "accepted" and game.player:
                        game.player.inv.add(tr["request_item"], int(tr["request_count"]))
                        game.notify(f"Intercambio completado con éxito (+{tr['request_count']}x {tr['request_item']})", S.C_GOOD)
                        self.client.submit(self.client.update_trade_status, tr["id"], "claimed")
            except Exception as ex:
                self.last_error = str(ex)
            self._trade_future = None

        # Detectar y enviar deltas locales de forma periódica (evita serializar a 60 FPS)
        self._delta_timer -= dt
        if self._delta_timer <= 0:
            self._delta_timer = self.DELTA_CHECK_INTERVAL
            self._collect_and_push_deltas(game)

        # Enviar posición del jugador por REST (2.0s si WebSocket activo, 0.28s fallback si no)
        self._player_timer -= dt
        self._heartbeat_t += dt
        if self._player_timer <= 0:
            rt_ok = self.realtime.is_joined()
            self._player_timer = self.PLAYER_SYNC_INTERVAL if rt_ok else self.PLAYER_FALLBACK_INTERVAL
            if self._player_future is None or self._player_future.done():
                payload = self._serialize_player(game)
                sig = (
                    int(payload["x"] // 2), int(payload["y"] // 2),
                    payload["facing_x"], payload["facing_y"],
                    payload["level_loc"], payload["hp"],
                    payload["held_item"], payload["swinging"], payload["dead"],
                )
                if sig != self._last_sent_sig or self._heartbeat_t >= 0.85:
                    self._last_sent_sig = sig
                    self._heartbeat_t = 0.0
                    self._player_future = self.client.submit(self.client.upsert_player, self.room_id, payload)
            if self._poll_future is None:
                self._poll_future = self.client.submit(self.client.fetch_online_players, self.room_id)

        # Sondeo periódico del mundo compartido
        self._world_timer -= dt
        if self._world_timer <= 0:
            self._world_timer = self.WORLD_POLL_INTERVAL
            if self._world_future is None:
                loc = level_loc_key(game.level)
                if getattr(self.client, "_is_web", False):
                    async def _w_coro(rid=self.room_id, l=loc):
                        return (l, await self.client.fetch_world_level_async(rid, l))
                    self._world_future = self.client.submit(_w_coro)
                else:
                    self._world_future = self.client.submit(
                        lambda: (loc, self.client.fetch_world_level(self.room_id, loc))
                    )

        # Sondeo periódico del chat de la sala
        self._chat_timer -= dt
        if self._chat_timer <= 0:
            self._chat_timer = self.CHAT_POLL_INTERVAL
            if self._chat_future is None:
                self._chat_future = self.client.submit(self.client.fetch_chat_messages, self.room_id, 18)

        # Sondeo periódico de grupos y misiones compartidas
        self._party_timer -= dt
        if self._party_timer <= 0:
            self._party_timer = 2.5
            if self._party_future is None:
                sc = self.quest_scope()
                if getattr(self.client, "_is_web", False):
                    async def _p_coro(rid=self.room_id, pid=self.player_id, s=sc):
                        return (
                            await self.client.fetch_party_state_async(rid, pid),
                            await self.client.fetch_quests_async(rid, s),
                        )
                    self._party_future = self.client.submit(_p_coro)
                else:
                    self._party_future = self.client.submit(
                        lambda: (self.client.fetch_party_state(self.room_id, self.player_id),
                                 self.client.fetch_quests(self.room_id, sc))
                    )
            if self._trade_future is None:
                self._trade_future = self.client.submit(self.client.fetch_my_trades, self.room_id, self.player_id)

        # Persistir tiempo transcurrido de la sala
        self._elapsed_timer -= dt
        if self._elapsed_timer <= 0:
            self._elapsed_timer = self.ROOM_ELAPSED_INTERVAL
            self.client.submit(self.client.update_room_elapsed, self.room_id, game.elapsed)

    def quest_scope(self):
        return str(self.my_party["id"]) if self.my_party else "room"

    def push_quest(self, quest_id, progress, status="active"):
        self.client.submit(self.client.upsert_quest_progress, self.room_id, self.quest_scope(), quest_id, progress, status)

    def send_chat(self, message):
        """Envía un mensaje de chat al servidor de forma asíncrona."""
        clean = (message or "").strip()[:240]
        if not clean:
            return
        self.chat_messages.append({"player_id": self.player_id, "nickname": self.nickname, "message": clean})
        if len(self.chat_messages) > 18:
            self.chat_messages = self.chat_messages[-18:]
        self.client.submit(self.client.send_chat_message, self.room_id, self.player_id, self.nickname, clean)

    def save_and_leave(self, game):
        """Guarda el estado final del jugador/sala y lo marca desconectado."""
        try:
            self.realtime.close()
        except Exception:
            pass
        try:
            if game.player:
                self.client.upsert_player(self.room_id, self._serialize_player(game))
            self.client.update_room_elapsed(self.room_id, game.elapsed)
            self.client.mark_player_offline(self.room_id, self.player_id)
        except Exception:
            pass
