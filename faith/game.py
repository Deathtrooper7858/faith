"""Bucle principal y máquina de estados del juego."""
import math
import random
import sys
import time
import pygame

from . import audio, items, save, settings as S
from .entities.drops import scatter
from .entities.npc import build_world_settlements
from .entities.player import Player
from .fx import lighting
from .inventory import ItemStack
from .net import config as net_config
from .net.supabase_client import SupabaseRestClient
from .net.sync import MultiplayerSession
from .ui import keybinds as KB, menus, widgets as W
from .ui.gamepad import GamepadManager
from .ui.hud import HUD, hotbar_rect
from .ui.inventory_ui import InventoryUI
from .ui.touch_controls import TouchControls, finger_pos
from .world import terrain as T
from .world.level import Overworld, Cave
from .world.objects import roll_loot
from .world.quests import QUESTS, QuestManager

TS = S.TILE


def _friendly_net_error(ex: Exception) -> str:
    msg = str(ex or "")
    low = msg.lower()
    if any(k in low for k in (
        "network", "failed to fetch", "getaddrinfo", "urlopen error",
        "timed out", "timeout", "connection", "name resolution", "errno 11001",
        "socket", "offline", "err_internet",
    )):
        return "Sin conexión a internet. El modo Multijugador requiere conexión; puedes volver al menú y jugar en solitario."
    return msg


class _NPCDrawProxy:
    __slots__ = ("npc", "quests", "sort_y")

    def __init__(self, npc, quests):
        self.npc = npc
        self.quests = quests
        self.sort_y = npc.sort_y

    def draw(self, surf, cx, cy):
        self.npc.draw(surf, cx, cy, self.quests)


class Game:
    def __init__(self, screen=None, headless=False):
        if sys.platform.startswith("win"):
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FaithOfSurviving.Game.2")
            except Exception:
                pass
        pygame.init()
        self.headless = headless
        flags = 0 if sys.platform == "emscripten" else (pygame.SCALED | pygame.RESIZABLE)
        self.screen = screen or pygame.display.set_mode((S.SCREEN_W, S.SCREEN_H), flags)
        pygame.display.set_caption(S.TITLE)
        try:
            import os
            icon_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icon.png")
            if os.path.isfile(icon_path):
                pygame.display.set_icon(pygame.image.load(icon_path))
        except Exception:
            pass
        self.mouse_visible = False
        try:
            pygame.mouse.set_visible(False)
        except Exception:
            pass
        self.clock = pygame.time.Clock()
        audio.init()
        items.build_special_icons()
        self.lighting = lighting.Lighting()
        self.weather = lighting.Weather()
        self.hud = HUD()
        self.inv_ui = InventoryUI()
        self.touch = TouchControls()
        self.state = "title"
        self.running = True
        self.debug = False
        self.show_controls = False
        self.show_lore = False
        self.seed = 0
        self.level = None
        self.overworld = None
        self.caves = {}
        self.player = None
        self.elapsed = 0.0
        self.focus = None
        self.focus_text = ""
        self.cam = [0.0, 0.0]
        self.shake_amt = 0.0
        self.flash_col = None
        self.flash_a = 0.0
        self.fade = 0.0
        self.fade_job = None
        self._fade_surface = pygame.Surface((S.SCREEN_W, S.SCREEN_H))
        self._flash_surface = pygame.Surface((S.SCREEN_W, S.SCREEN_H), pygame.SRCALPHA)
        self.autosave_t = S.AUTOSAVE_SECONDS
        self.death_t = 0.0
        self.grave_msg = ""
        self.was_night = False
        self.last_day = 1
        self.fps = 60.0
        self._frame_i = 0
        self.sleeping = 0.0
        # menús y multijugador
        self.net_client = SupabaseRestClient()
        self.profile = net_config.load_player_profile()
        if self.profile.get("access_token"):
            self.net_client.access_token = self.profile["access_token"]
        if self.profile.get("refresh_token"):
            self.net_client.refresh_token = self.profile["refresh_token"]
        self.net_client.on_tokens_updated = self._on_tokens_updated
        self.mp_session = None
        self.mp_menu = None
        self.auth_menu = None
        self.chat_ui = menus.ChatOverlay()
        self.npc_dialog = menus.NPCDialogOverlay()
        self.quest_ui = menus.QuestPartyOverlay()
        self.world_map = menus.WorldMapOverlay()
        self.trade_ui = menus.TradeOverlay()
        self.keybinds = KB.load_keybinds()
        self.gamepad_binds = KB.load_gamepad_binds()
        self.prefs = KB.load_prefs()
        if "touch_enabled" in self.prefs and isinstance(self.prefs["touch_enabled"], bool):
            te = self.prefs["touch_enabled"]
            self.touch.enabled = te
            self.touch.visible = te
            self.touch._user_disabled = not te
            if te and getattr(self.touch, "_base_surf", None) is None:
                self.touch._init_surfaces()
        self.gamepad = GamepadManager()
        self.gp_cursor = [S.SCREEN_W / 2.0, S.SCREEN_H / 2.0]
        self.gp_cursor_active = False
        self.options_ui = menus.OptionsControlsOverlay(
            self.keybinds, KB.save_keybinds, lambda: setattr(self, "show_controls", False),
            gamepad_binds=self.gamepad_binds, on_save_gp_cb=KB.save_gamepad_binds,
            prefs=self.prefs, on_save_prefs_cb=KB.save_prefs,
            get_touch_cb=lambda: self.touch.enabled, toggle_touch_cb=self.toggle_touch,
            get_fs_cb=self.is_fullscreen, toggle_fs_cb=self.toggle_fullscreen,
        )
        self.quests = QuestManager()
        self.npcs = []
        self.settlements = []
        self._mp_future = None
        self._mp_action = None
        self._mp_list_future = None
        self.bg_level = Overworld(20240607)
        self.bg_t = 0.0
        self.title = None
        self._build_menus()
        self.pause_menu = menus.Pause(self.resume, self.save_game, lambda: setattr(self, "show_controls", True),
                                      audio.toggle_mute, self.to_title, self.toggle_touch, lambda: self.touch.enabled,
                                      is_apk=self.touch.is_apk)

    def toggle_touch(self):
        self.touch.enabled = not self.touch.enabled
        self.touch.visible = self.touch.enabled
        self.touch._user_disabled = not self.touch.enabled
        if self.touch.enabled and getattr(self.touch, "_base_surf", None) is None:
            self.touch._init_surfaces()
        self.prefs["touch_enabled"] = self.touch.enabled
        KB.save_prefs(self.prefs)

    def is_fullscreen(self):
        if sys.platform == "emscripten" or "pygbag" in sys.modules:
            try:
                import platform
                win = getattr(platform, "window", None)
                fn = getattr(win, "__faithIsFullscreen", None) if win else None
                if callable(fn):
                    return bool(fn())
            except Exception:
                pass
            return False
        return bool(pygame.display.get_surface() and (pygame.display.get_surface().get_flags() & pygame.FULLSCREEN))

    def toggle_fullscreen(self):
        if sys.platform == "emscripten" or "pygbag" in sys.modules:
            try:
                import platform
                win = getattr(platform, "window", None)
                if win:
                    handled = win.eval("Date.now() - (window.__faithFsHandledAt || 0) < 500")
                    if handled:
                        return
                    fn = getattr(win, "__faithToggleFullscreen", None)
                    if callable(fn):
                        fn()
                        return
            except Exception:
                pass
        try:
            pygame.display.toggle_fullscreen()
        except Exception:
            pass

    # ══ menús / estados ══════════════════════════════════════════════════
    def _build_menus(self):
        self.title = menus.Title(save.exists(), self.new_game, self.continue_game, self.quit,
                                 lambda: setattr(self, "show_controls", True),
                                 on_multiplayer=self.open_multiplayer,
                                 on_lore=lambda: setattr(self, "show_lore", True))

    def open_multiplayer(self):
        if not self.profile.get("access_token"):
            self.state = "auth"
            self.auth_menu = menus.AuthMenu(
                self.profile.get("auth_email", ""),
                self.profile.get("nickname", ""),
                on_back=self._back_from_mp,
                on_login=self._auth_login,
                on_signup=self._auth_signup,
            )
            return
        self.state = "multiplayer"
        self.mp_menu = menus.MultiplayerMenu(
            self.profile["nickname"],
            on_back=self._back_from_mp,
            on_join_general=self._mp_join_general,
            on_refresh=self._mp_refresh_rooms,
            on_join_room=self._mp_join_room,
            on_join_code=self._mp_join_code,
            on_create_room=self._mp_create_room,
            on_nick_change=self._on_nick_change,
            on_logout=self._auth_logout,
            email=self.profile.get("auth_email", ""),
        )
        if not self.net_client.configured:
            self.mp_menu.set_status("Supabase no configurado (.env / SUPABASE_URL)", S.C_BAD)
        else:
            self._mp_refresh_rooms()

    def _on_tokens_updated(self, res):
        if res and res.get("access_token"):
            self.profile["access_token"] = res["access_token"]
            if res.get("refresh_token"):
                self.profile["refresh_token"] = res["refresh_token"]
            net_config.save_player_profile(self.profile["player_id"], self.profile["nickname"], self.profile)

    def _auth_login(self, email, password):
        if not self.net_client.configured:
            self.auth_menu.set_status("Falta configuración de Supabase.", S.C_BAD)
            return
        if self._mp_future and not self._mp_future.done():
            return
        self.auth_menu.busy = True
        self.auth_menu.set_status("Iniciando sesión...", S.C_GOLD)
        self._mp_action = "login"
        self._mp_future = self.net_client.submit(self.net_client.sign_in, email, password)

    def _auth_signup(self, email, password, nickname):
        if not self.net_client.configured:
            self.auth_menu.set_status("Falta configuración de Supabase.", S.C_BAD)
            return
        if self._mp_future and not self._mp_future.done():
            return
        clean_nick = (nickname or self.profile.get("nickname") or "Superviviente").strip()[:18]
        self._on_nick_change(clean_nick)
        self.auth_menu.busy = True
        self.auth_menu.set_status("Creando cuenta...", S.C_GOLD)
        self._mp_action = "signup"
        self._mp_future = self.net_client.submit(self.net_client.sign_up, email, password, clean_nick)

    def _auth_logout(self):
        self.net_client.access_token = None
        self.profile["access_token"] = ""
        self.profile["refresh_token"] = ""
        self.profile["auth_user_id"] = ""
        net_config.save_player_profile(self.profile["player_id"], self.profile["nickname"], self.profile)
        self.open_multiplayer()

    def _back_from_mp(self):
        self._mp_future = None
        self._mp_action = None
        self._mp_list_future = None
        self.state = "title"
        self._build_menus()

    def _on_nick_change(self, nick):
        clean = (nick or "Superviviente").strip()[:18] or "Superviviente"
        self.profile["nickname"] = clean
        net_config.save_player_profile(self.profile["player_id"], clean, self.profile)

    def _mp_run_task(self, action, status_msg, fn, *args):
        if not self.net_client.configured:
            self.mp_menu.set_status("Falta configuración de Supabase.", S.C_BAD)
            return
        if self._mp_future and not self._mp_future.done():
            return
        self.mp_menu.busy = True
        self.mp_menu.set_status(status_msg, S.C_GOLD)
        self._mp_action = action
        self._mp_future = self.net_client.submit(fn, *args)

    def _mp_refresh_rooms(self):
        if not self.net_client.configured:
            self.mp_menu.set_status("Falta configuración de Supabase.", S.C_BAD)
            return
        if self._mp_list_future and not self._mp_list_future.done():
            return
        self.mp_menu.set_status("Cargando salas y jugadores...", S.C_GOLD)
        if getattr(self.net_client, "_is_web", False):
            async def _list_coro():
                rooms = await self.net_client.list_rooms_async()
                gen_p = await self.net_client.fetch_general_online_players_async()
                return (rooms, gen_p)
            self._mp_list_future = self.net_client.submit(_list_coro)
        else:
            self._mp_list_future = self.net_client.submit(
                lambda: (self.net_client.list_rooms(), self.net_client.fetch_general_online_players())
            )

    def _mp_join_general(self):
        self._pending_room_pw = ""
        self._pending_room_owned = False
        self._mp_run_task("join", "Conectando al Servidor General...", self.net_client.get_general_room)

    def _mp_join_room(self, room):
        if room.get("_saved") or room.get("_saved_pw"):
            pw = str(room.get("_saved_pw") or "")
            self._pending_room_pw = pw
            self._pending_room_owned = bool(room.get("_owned", False))
            self._mp_run_task("join", f"Entrando a {room.get('name', 'sala')}...",
                              self.net_client.join_room_by_code, room["code"], pw)
        else:
            self._pending_room_pw = ""
            self._pending_room_owned = False
            self._mp_run_task("join", f"Entrando a {room.get('name', 'sala')}...", lambda: room)

    def _mp_join_code(self, code, password):
        self._pending_room_pw = (password or "").strip()
        self._pending_room_owned = False
        self._mp_run_task("join", "Buscando sala...", self.net_client.join_room_by_code, code, password)

    def _mp_create_room(self, name, seed_str, password):
        try:
            seed = int(seed_str.strip()) if seed_str and seed_str.strip() else random.randrange(1, 10 ** 8)
        except ValueError:
            self.mp_menu.set_status("La semilla debe ser un número entero.", S.C_BAD)
            return
        self._pending_room_pw = (password or "").strip()
        self._pending_room_owned = True
        self._mp_run_task(
            "join",
            "Creando sala en servidor...",
            self.net_client.create_room,
            name,
            seed,
            20,
            bool(password.strip()),
            password.strip(),
            self.profile["nickname"],
        )

    def _start_multiplayer_world(self, room):
        if not room:
            if self.mp_menu:
                self.mp_menu.set_status("No se encontró la sala.", S.C_BAD)
            return
        if not room.get("is_general"):
            net_config.save_visited_room(
                net_config.account_storage_key(self.profile),
                room,
                password=getattr(self, "_pending_room_pw", ""),
                owned=getattr(self, "_pending_room_owned", False),
            )
        self.seed = int(room.get("seed", 202601))
        self.overworld = Overworld(self.seed)
        self.caves = {}
        self.level = self.overworld
        self.player = Player(self)
        self.player.teleport(0, 0)
        self.player.inv.slots[1] = ItemStack("apple", 3)
        self.elapsed = float(room.get("elapsed", 0.0))
        self.quests = QuestManager()
        self.weather = lighting.Weather(self.seed)
        self.npcs, self.settlements = build_world_settlements(self.overworld)
        self.mp_session = MultiplayerSession(
            self.net_client, room, self.profile["player_id"], self.profile["nickname"]
        )
        self.mp_session.seed_initial_structs(self.overworld)
        if getattr(self.net_client, "_is_web", False):
            self.net_client.submit(self.mp_session.load_initial_state_async, self)
        else:
            self.mp_session.load_initial_state(self)
        self._after_load(rebuild_settlements=False)
        code_txt = f"Código: {room.get('code', '')}"
        self.hud.show_banner(room.get("name", "Multijugador"), f"En línea · {code_txt}", 4.0)
        self.grave_msg = ""

    def quit(self):
        if self.state in ("play", "paused", "dead") and self.player:
            self.save_game(silent=True)
        if self.mp_session:
            self.mp_session.save_and_leave(self)
            self.mp_session = None
        self.net_client.close()
        self.running = False

    def resume(self):
        self.state = "play"

    def to_title(self):
        self.save_game(silent=True)
        if self.mp_session:
            self.mp_session.save_and_leave(self)
            self.mp_session = None
        self.state = "title"
        self._build_menus()

    # ══ partida ══════════════════════════════════════════════════════════
    def new_game(self, seed=None):
        self.seed = seed if seed is not None else random.randrange(1, 10 ** 9)
        self.overworld = Overworld(self.seed)
        self.caves = {}
        self.level = self.overworld
        self.player = Player(self)
        self.player.teleport(0, 0)
        self.player.inv.slots[1] = ItemStack("apple", 3)      # la mano (ranura 1) queda libre para recolectar
        self.elapsed = 0.0
        self.quests = QuestManager()
        self.weather = lighting.Weather(self.seed)
        self._after_load()
        self.hud.show_banner("Día 1", "Reúne madera con las manos. Pulsa I para ver recetas.", 5.0)
        self.grave_msg = ""

    def _after_load(self, rebuild_settlements=True):
        self.state = "play"
        self.focus = None
        self.player.inv.cursor = None
        self.level.ensure(self.player.x, self.player.y, 2, budget=25)
        self.cam = [self.player.x - S.SCREEN_W / 2, self.player.y - 24 - S.SCREEN_H / 2]
        self.hud.minimap.reset(self.level, (int(self.player.x // TS), int(self.player.y // TS)))
        if rebuild_settlements:
            self.npcs, self.settlements = build_world_settlements(self.overworld)
        self._ensure_clear_spawn()
        self.last_day = self.day
        self.autosave_t = S.AUTOSAVE_SECONDS
        self.was_night = self.level_darkness() > 110

    def _ensure_clear_spawn(self):
        """Asegura que el jugador nunca aparezca atascado en una valla, muro u objeto."""
        p, lv = self.player, self.level
        if not p or not lv:
            return
        tx0, ty0 = int(p.x // TS), int(p.y // TS)
        if lv.tile(tx0, ty0) not in T.SOLID and (tx0, ty0) not in lv.structs:
            return
        for r in range(1, 10):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    tx, ty = tx0 + dx, ty0 + dy
                    if lv.tile(tx, ty) not in T.SOLID and (tx, ty) not in lv.structs:
                        p.teleport((tx + 0.5) * TS, (ty + 0.5) * TS)
                        self.cam = [p.x - S.SCREEN_W / 2, p.y - 24 - S.SCREEN_H / 2]
                        return

    def continue_game(self):
        d = save.read()
        if not d:
            self.new_game()
            return
        try:
            self._load(d)
        except Exception as ex:                       # partida corrupta: no tirar el juego
            print("No se pudo cargar la partida:", ex, file=sys.stderr)
            self.new_game()

    def _load(self, d):
        from .world.structures import Structure
        self.seed = d["seed"]
        self.overworld = Overworld(self.seed)
        self.overworld.removed = set(d.get("removed", []))
        for sd in d.get("structs", []):
            st = Structure.from_json(sd)
            if st:
                self.overworld.structs[(st.tx, st.ty)] = st
        self.caves = {}
        for key, cd in d.get("caves", {}).items():
            tx, ty = map(int, key.split(","))
            cave = self._make_cave((tx, ty))
            cave.removed = set(cd.get("removed", []))
            for sd in cd.get("structs", []):
                st = Structure.from_json(sd)
                if st:
                    cave.structs[(st.tx, st.ty)] = st
            cave.populated = bool(cd.get("populated", False))
        self.elapsed = d.get("elapsed", 0.0)
        self.player = Player(self)
        self.player.load_json(d["player"])
        self.level = self.overworld
        loc = d.get("level")
        if loc:
            key = tuple(loc)
            self.level = self.caves.get(key) or self._make_cave(key)
        self.quests.load_json(d.get("quests", {}))
        self.weather = lighting.Weather(self.seed)
        self._after_load()
        self.hud.show_banner(f"Día {self.day}", "Partida cargada", 2.5)

    def _make_cave(self, door_tile):
        seed = (self.seed * 31 + door_tile[0] * 7919 + door_tile[1] * 104729) & 0x7FFFFFFF
        cave = Cave(seed, door_tile)
        self.caves[door_tile] = cave
        return cave

    def save_game(self, silent=False):
        if not self.player or self.player.dead:
            return
        if self.mp_session:
            try:
                payload = self.mp_session._serialize_player(self)
                self.net_client.submit(self.net_client.upsert_player, self.mp_session.room_id, payload)
                self.net_client.submit(self.net_client.update_room_elapsed, self.mp_session.room_id, self.elapsed)
                if not silent:
                    self.notify("Progreso sincronizado en servidor", S.C_GOOD)
            except Exception as ex:
                if not silent:
                    self.notify("Error al sincronizar", S.C_BAD)
            return
        try:
            caves = {}
            for k, c in self.caves.items():
                caves[f"{k[0]},{k[1]}"] = {"removed": sorted(c.removed), "populated": c.populated,
                                           "structs": [s.to_json() for s in c.structs.values()]}
            loc = list(self.level.door_tile) if self.level.is_cave else None
            save.write({"seed": self.seed, "elapsed": self.elapsed, "player": self.player.to_json(),
                        "removed": sorted(self.overworld.removed),
                        "structs": [s.to_json() for s in self.overworld.structs.values()],
                        "caves": caves, "level": loc, "quests": self.quests.to_json()})
            if not silent:
                self.notify("Partida guardada", S.C_GOOD)
        except OSError as ex:
            print("Error al guardar:", ex, file=sys.stderr)
            if not silent:
                self.notify("No se pudo guardar", S.C_BAD)

    # ══ tiempo ═══════════════════════════════════════════════════════════
    @property
    def time_frac(self):
        return (S.START_TIME_FRAC + self.elapsed * 1000.0 / S.DAY_LENGTH_MS) % 1.0

    @property
    def day(self):
        return int(S.START_TIME_FRAC + self.elapsed * 1000.0 / S.DAY_LENGTH_MS) + 1

    @property
    def ui_open(self):
        return self.inv_ui.open

    def level_darkness(self):
        if self.level and self.level.is_cave:
            return S.CAVE_DARK
        return lighting.ambient(self.time_frac)[1] + self.weather.intensity * 26

    # ══ callbacks para otras clases ══════════════════════════════════════
    def notify(self, text, color=S.C_TEXT):
        self.hud.toasts.add(text, color)

    def toast_item(self, item_id, n):
        self.hud.toasts.add(items.ITEMS[item_id].name, S.C_TEXT, item_id, key=item_id, n=n)

    def shake(self, amount):
        self.shake_amt = min(14.0, max(self.shake_amt, amount))

    def flash_screen(self, color, alpha):
        self.flash_col, self.flash_a = color, alpha

    def on_player_death(self, level):
        self.state = "dead"
        self.death_t = 0.0
        self.inv_ui.open = False
        p = self.player
        # tumba: un cofre con las pertenencias
        stacks = [s for s in p.inv.slots if s] + [s for s in p.inv.armor.values() if s]
        self.grave_msg = ""
        if stacks:
            tx0, ty0 = int(p.x // TS), int((p.y - 8) // TS)
            spot = None
            for r in range(0, 6):
                for dy in range(-r, r + 1):
                    for dx in range(-r, r + 1):
                        if max(abs(dx), abs(dy)) == r and level.can_place("chest", tx0 + dx, ty0 + dy):
                            spot = (tx0 + dx, ty0 + dy)
                            break
                    if spot:
                        break
                if spot:
                    break
            if spot:
                chest = level.add_structure("chest", *spot)
                it = iter(stacks)
                for i in range(len(chest.items)):
                    st = next(it, None)
                    if st is None:
                        break
                    chest.items[i] = st
                for st in it:
                    scatter(level, (spot[0] + 0.5) * TS, (spot[1] + 0.5) * TS, st.id, st.count, 80, st.dur)
                self.grave_msg = "Tus objetos quedaron en un cofre donde caíste"
            else:
                for st in stacks:
                    scatter(level, p.x, p.y, st.id, st.count, 80, st.dur)
                self.grave_msg = "Tus objetos quedaron en el suelo donde caíste"
            p.inv.slots = [None] * len(p.inv.slots)
            p.inv.armor = {k: None for k in p.inv.armor}
            p.inv.cursor = None

    def respawn(self):
        p = self.player
        p.respawn()
        self.level = self.overworld
        sp = p.spawn_point
        if sp and (int(sp[0]), int(sp[1])) in self.overworld.structs:
            p.teleport((sp[0] + 0.5) * TS, (sp[1] + 1.5) * TS)
        else:
            p.teleport(0, 0)
        self.level.ensure(p.x, p.y, 2, budget=25)
        self.cam = [p.x - S.SCREEN_W / 2, p.y - 24 - S.SCREEN_H / 2]
        self.hud.minimap.reset(self.level, (int(p.x // TS), int(p.y // TS)))
        self.state = "play"
        self.hud.show_banner("De vuelta", "Recupera tus cosas… si puedes", 3.0)
        self.save_game(silent=True)

    # ══ transiciones ═════════════════════════════════════════════════════
    def transition(self, job):
        if self.fade_job is None:
            self.fade_job = [job, 0.0, 0]          # [función, tiempo, fase]

    def _update_fade(self, dt):
        if self.fade_job is None:
            return
        job = self.fade_job
        job[1] += dt
        if job[2] == 0:
            self.fade = min(1.0, job[1] / 0.25)
            if job[1] >= 0.25:
                job[0]()
                job[2], job[1] = 1, 0.0
        else:
            self.fade = max(0.0, 1.0 - job[1] / 0.3)
            if job[1] >= 0.3:
                self.fade, self.fade_job = 0.0, None

    def enter_cave(self, door_tile):
        def job():
            cave = self.caves.get(door_tile) or self._make_cave(door_tile)
            self.level = cave
            if self.mp_session:
                self.mp_session.ensure_level_loaded(cave)
            cave.populate(self.day)
            x, y = cave.spawn_pos
            self.player.teleport(x, y + 10)
            cave.ensure(x, y, 2, budget=25)
            self.cam = [x - S.SCREEN_W / 2, y - S.SCREEN_H / 2]
            self.hud.minimap.reset(cave, (int(x // TS), int(y // TS)))
            self.hud.show_banner("La cueva", "Cuidado con la oscuridad", 2.2)
            audio.play("door")
        self.transition(job)

    def leave_cave(self):
        def job():
            door = self.level.door_tile
            self.level = self.overworld
            if self.mp_session:
                self.mp_session.ensure_level_loaded(self.overworld)
            self.player.teleport((door[0] + 0.5) * TS, (door[1] + 1) * TS + 30)
            self.level.ensure(self.player.x, self.player.y, 2, budget=25)
            self.cam = [self.player.x - S.SCREEN_W / 2, self.player.y - 24 - S.SCREEN_H / 2]
            self.hud.minimap.reset(self.level, (int(self.player.x // TS), int(self.player.y // TS)))
            audio.play("door")
        self.transition(job)

    def on_quest_event(self, kind, target, count=1):
        changed = (
            self.quests.on_item_gained(target, count)
            if kind == "gather"
            else self.quests.on_kill(target)
        )
        for qid in changed:
            if self.quests.is_ready(qid):
                self.notify(f"¡Misión lista: {QUESTS[qid]['title']}!", S.C_GOOD)
            if self.mp_session:
                self.mp_session.push_quest(qid, self.quests.active[qid], "active")

    # ══ interacción ══════════════════════════════════════════════════════
    def compute_focus(self):
        p = self.player
        best, bd = None, 1e9
        px, py = p.x, p.y - 14
        if not self.level.is_cave:
            for npc in self.npcs:
                d = math.hypot(npc.x - px, npc.y - py)
                if d < 88 and d < bd:
                    best, bd = ("npc", npc), d
        for st in self.level.structs_near(px, py, 96):
            if st.interactive:
                cx, cy = st.center()
                d = math.hypot(cx - px, cy - py) - 8
                if d < bd:
                    best, bd = ("struct", st), d
        for o in self.level.objects_near(px, py, 120):
            if o.interactive:
                d = math.hypot(o.x - px, o.y - 20 - py)
                lim = 100 if o.kind == "cavedoor" else 84
                if d < lim and d < bd:
                    best, bd = ("object", o), d
        if best is None or bd > 56:
            wx, wy = p.x + p.fx * 44, p.y - 6 + p.fy * 44
            if self.level.tile(int(wx // TS), int(wy // TS)) in T.WATER and bd > 40:
                best = ("water", None)
        self.focus = best
        self.focus_text = self._focus_label(best)

    def _focus_label(self, f):
        if not f:
            return ""
        kind, o = f
        if kind == "npc":
            return f"[E] Hablar con {o.name}"
        if kind == "water":
            h = self.player.inv.held()
            return "[E] Llenar botella" if h and h.id == "bottle" else "[E] Beber agua"
        if kind == "struct":
            return {"crafting_table": "[E] Usar mesa de crafteo", "oven": "[E] Usar horno", "chest": "[E] Abrir cofre",
                    "bed": "[E] Dormir" if self.level_darkness() > 100 else "[E] Fijar reaparición aquí",
                    "door": "[E] Cerrar puerta" if o.open else "[E] Abrir puerta"}.get(o.kind, "[E] Usar")
        if o.kind == "cavedoor":
            return "[E] Salir de la cueva" if self.level.is_cave else "[E] Entrar a la cueva"
        return "[E] Abrir cofre antiguo"

    def interact(self):
        if not self.focus:
            return
        kind, o = self.focus
        p = self.player
        if kind == "npc":
            self.npc_dialog.show(o)
            return
        if kind == "water":
            p.drink_from(self.level)
        elif kind == "object":
            if o.kind == "cavedoor":
                if self.level.is_cave:
                    self.leave_cave()
                else:
                    self.enter_cave((int(o.x // TS), int((o.y - 2) // TS)))
            else:
                self._open_loot(o)
        else:
            if o.kind == "crafting_table":
                self.inv_ui.show(self, tab=1)
            elif o.kind == "oven":
                self.inv_ui.show(self, tab=4)
            elif o.kind == "chest":
                self.inv_ui.show(self, chest=o)
            elif o.kind == "bed":
                self._use_bed(o)
            elif o.kind == "door":
                if o.open and o.rect().colliderect(p.foot_rect()):
                    self.notify("Hay algo en el camino", S.C_BAD)
                else:
                    o.open = not o.open
                    audio.play("door", 0.7)

    def _open_loot(self, o):
        rng = random.Random(hash((self.seed, o.uid)) & 0xFFFFFFFF)
        for item, n in roll_loot(rng):
            scatter(self.level, o.x, o.y - 14, item, n, 100)
        self.level.fx.chips(o.x, o.y - 20, "spark", 14)
        self.level.fx.ring(o.x, o.y - 20, (255, 230, 140))
        audio.play("levelup", 0.7)
        self.level.remove_object(o)
        self.notify("¡Cofre antiguo abierto!", S.C_GOLD)

    def _use_bed(self, bed):
        p = self.player
        p.spawn_point = (bed.tx, bed.ty)
        if self.level_darkness() > 100 and not self.level.is_cave:
            def job():
                target = (self.elapsed * 1000.0 / S.DAY_LENGTH_MS)
                frac = (S.START_TIME_FRAC + target) % 1.0
                add = ((S.START_TIME_FRAC + 0.02 - frac) % 1.0) * S.DAY_LENGTH_MS / 1000.0
                self.elapsed += add
                if self.mp_session:
                    self.mp_session.broadcast_time(self.elapsed)
                p.hp = min(S.MAX_HEALTH, p.hp + 40)
                p.stamina = S.MAX_STAMINA
                p.food = max(10.0, p.food - 12)
                p.thirst = max(10.0, p.thirst - 14)
                for m in list(self.level.mobs):
                    if m.hostile:
                        m.remove = True
                audio.play("sleep")
                self.hud.show_banner(f"Día {self.day}", "Has dormido hasta el amanecer", 3.0)
            self.transition(job)
        else:
            self.notify("Reaparición fijada en esta cama", S.C_GOOD)
            audio.play("place", 0.6)

    # ══ eventos ══════════════════════════════════════════════════════════
    def handle_event(self, e):
        if e.type == pygame.QUIT:
            self.quit()
            return
        # Registrar eventos táctiles nativos globalmente y filtrar ratones sintéticos en TODOS los menús y estados
        self.touch.register_finger_event(e)
        if self.touch.is_synthetic_mouse(e):
            return
        if e.type == pygame.MOUSEMOTION and not getattr(e, "gp_synth", False):
            self.gp_cursor = [float(e.pos[0]), float(e.pos[1])]
        if hasattr(pygame, "WINDOWFOCUSLOST") and e.type == pygame.WINDOWFOCUSLOST:
            if self.state == "play" and not self.inv_ui.open:
                self.state = "paused"
            return
        if hasattr(pygame, "ACTIVEEVENT") and e.type == pygame.ACTIVEEVENT and getattr(e, "gain", 1) == 0 and getattr(e, "state", 0) & 2:
            if self.state == "play" and not self.inv_ui.open:
                self.state = "paused"
            return
        if self.show_lore:
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN) or (hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN):
                self.show_lore = False
            return
        if self.show_controls:
            self.options_ui.handle_event(e)
            return
        self.gamepad.handle_event(e)
        if e.type == pygame.KEYDOWN and e.key == pygame.K_F11:
            pygame.display.toggle_fullscreen()
            return
        if e.type == pygame.KEYDOWN and e.key == self.keybinds["mute"] and not (self.mp_session and self.chat_ui.open):
            audio.toggle_mute()
        if self.state == "title":
            self.title.event(e)
        elif self.state == "auth":
            if self.auth_menu:
                self.auth_menu.event(e)
        elif self.state == "multiplayer":
            if self.mp_menu:
                self.mp_menu.event(e)
        elif self.state == "paused":
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                self.state = "play"
            else:
                self.pause_menu.event(e)
        elif self.state == "dead":
            is_tap = (e.type == pygame.MOUSEBUTTONDOWN and e.button == 1) or (hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN)
            if ((e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_SPACE)) or is_tap) and self.death_t > 2.2:
                self.respawn()
        elif self.state == "play":
            self._play_event(e)

    def _play_event(self, e):
        p = self.player
        if self.fade_job:
            return

        # 1. Ignorar eventos de ratón sintéticos si los controles táctiles están activos (excepto eventos de mando)
        if self.touch.is_synthetic_mouse(e):
            return

        # 2. Selección en la barra de acceso rápido (Hotbar) con prioridad absoluta
        hotbar_pos = None
        if self.touch.enabled and hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            hotbar_pos = finger_pos(e)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            hotbar_pos = e.pos

        if hotbar_pos and not self.inv_ui.open:
            for i in range(S.HOTBAR_SLOTS):
                if hotbar_rect(i).inflate(14, 20).collidepoint(hotbar_pos):
                    p.inv.select(i)
                    self._click_consumed = True
                    audio.play("click", 0.3)
                    return

        # 3. Interfaz de inventario, diálogo NPC, misiones o chat si están abiertas
        if self.chat_ui.open:
            self.chat_ui.handle_event(e, self.mp_session)
            return
        if self.npc_dialog.open:
            self.npc_dialog.handle_event(e, self)
            return
        if self.quest_ui.open:
            self.quest_ui.handle_event(e, self)
            return
        if self.world_map.open:
            self.world_map.handle_event(e)
            return
        if self.trade_ui.open:
            self.trade_ui.handle_event(e, self)
            return
        if self.inv_ui.open:
            self.inv_ui.handle_event(e, self)
            return

        # 4. Controles táctiles en pantalla (joystick, atacar, esquiva, comer, mochila, pausa)
        if self.touch.handle_event(e, self):
            return

        # 4b. Clic con puntero (ratón o cursor del mando) en botones rápidos del HUD, minimapa o misiones
        hud_pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            hud_pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            hud_pos = finger_pos(e)
        if hud_pos and self.hud.handle_hud_click(hud_pos, self):
            self._click_consumed = True
            audio.play("click", 0.4)
            return

        # 5. Teclado y controles de escritorio
        if e.type == pygame.KEYDOWN:
            k = e.key
            kb = self.keybinds
            if k == pygame.K_ESCAPE:
                self.state = "paused"
            elif k in (kb["inventory"], pygame.K_TAB):
                self.inv_ui.show(self)
            elif k == kb["quests"]:
                self.quest_ui.toggle()
            elif k == kb["map"]:
                self.world_map.toggle()
            elif k == kb.get("trade", pygame.K_x):
                self.trade_ui.toggle()
            elif k == kb["chat"] and self.mp_session:
                self.chat_ui.toggle_or_prompt(self.mp_session)
            elif k == kb["interact"]:
                self.interact()
            elif k == kb["eat"]:
                p.eat_held()
            elif k == kb["dash"]:
                p.dash()
            elif k == kb["drop"]:
                self._drop_held()
            elif k == pygame.K_F3:
                self.debug = not self.debug
            elif pygame.K_1 <= k <= pygame.K_8:
                p.inv.select(k - pygame.K_1)
            elif hasattr(pygame, "K_KP1") and pygame.K_KP1 <= k <= pygame.K_KP8:
                p.inv.select(k - pygame.K_KP1)
            elif k == pygame.K_r:
                p.inv.sort_bag()
                audio.play("click", 0.45)
        elif e.type == pygame.MOUSEWHEEL:
            p.inv.scroll(-1 if e.y > 0 else 1)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            # En PC sin controles táctiles, clic izquierdo usa/ataca
            if not self.touch.enabled:
                wx, wy = e.pos[0] + self.cam[0], e.pos[1] + self.cam[1]
                p.use(self.level, wx, wy)
        elif self.touch.enabled and hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            # En móvil, tocar el terreno sólo coloca objetos (antorchas, muros, semillas)
            # NUNCA ataca ni da puñetazos al aire (el combate es con el botón dedicado ATACAR)
            h = p.inv.held()
            if h and h.d.kind == "placeable":
                fpos = finger_pos(e)
                if not self.touch.is_touch_in_controls(fpos):
                    wx, wy = fpos[0] + self.cam[0], fpos[1] + self.cam[1]
                    p.use(self.level, wx, wy)

    def _drop_held(self):
        p = self.player
        h = p.inv.held()
        if h:
            scatter(self.level, p.x + p.fx * 24, p.y - 10, h.id, h.count, 50, h.dur)
            p.inv.slots[p.inv.selected] = None

    def _update_gamepad_pointer(self, dt):
        gp = self.gamepad
        in_menu = (self.state in ("title", "auth", "multiplayer", "paused") or self.show_controls or self.show_lore
                   or self.inv_ui.open or self.npc_dialog.open or self.quest_ui.open or self.world_map.open
                   or self.trade_ui.open or self.chat_ui.open)
        cx_dx, cx_dy = gp.aim[0], gp.aim[1]
        if in_menu:
            if abs(gp.move[0]) > abs(cx_dx):
                cx_dx = gp.move[0]
            if abs(gp.move[1]) > abs(cx_dy):
                cx_dy = gp.move[1]
            if "quests" in gp.held_actions:
                cx_dy = -0.8
            elif "map" in gp.held_actions:
                cx_dy = 0.8
            if "trade" in gp.held_actions:
                cx_dx = -0.8
            elif "chat" in gp.held_actions:
                cx_dx = 0.8
        if abs(cx_dx) > 0.05 or abs(cx_dy) > 0.05:
            self.gp_cursor[0] = max(0.0, min(S.SCREEN_W - 1.0, self.gp_cursor[0] + cx_dx * 680.0 * dt))
            self.gp_cursor[1] = max(0.0, min(S.SCREEN_H - 1.0, self.gp_cursor[1] + cx_dy * 680.0 * dt))
            self.gp_cursor_active = True
            pos = (int(self.gp_cursor[0]), int(self.gp_cursor[1]))
            try:
                pygame.mouse.set_pos(pos)
            except Exception:
                pass
            self.handle_event(pygame.event.Event(pygame.MOUSEMOTION, {"pos": pos, "rel": (0, 0), "buttons": (0, 0, 0), "gp_synth": True}))
        elif not in_menu and self.state == "play" and (abs(gp.move[0]) > 0.05 or abs(gp.move[1]) > 0.05):
            self.gp_cursor_active = False

        if self.state == "dead" and self.death_t > 2.2 and (gp.just_pressed & {"attack", "pause"}):
            self.respawn()
            return True

        if in_menu and (gp.just_pressed & {"attack", "interact"}):
            self.gp_cursor_active = True
            pos = (int(self.gp_cursor[0]), int(self.gp_cursor[1]))
            btn = 3 if (self.inv_ui.open and "interact" in gp.just_pressed) else 1
            self.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": btn, "gp_synth": True}))
            self.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": pos, "button": btn, "gp_synth": True}))
            return True
        if not in_menu and self.state == "play" and self.gp_cursor_active and ("attack" in gp.just_pressed):
            pos = (int(self.gp_cursor[0]), int(self.gp_cursor[1]))
            if self.hud.handle_hud_click(pos, self):
                audio.play("click", 0.4)
                return True
            if self.touch.enabled and self.touch._on_touch_down(-2, pos, self):
                return True
            for i in range(S.HOTBAR_SLOTS):
                if hotbar_rect(i).inflate(10, 14).collidepoint(pos):
                    self.player.inv.select(i)
                    audio.play("click", 0.3)
                    return True
        if in_menu and ("dash" in gp.just_pressed or "pause" in gp.just_pressed):
            if self.show_controls:
                if self.options_ui and self.options_ui.listening_action:
                    self.options_ui.listening_action = None
                    audio.play("click")
                    return True
                self.show_controls = False
                return True
            if self.show_lore:
                self.show_lore = False
                return True
            if self.state == "paused":
                self.resume()
                return True
            if self.state == "multiplayer":
                self._back_from_mp()
                return True
            if self.state == "auth":
                self.state = "title"
                return True
            if self.chat_ui.open:
                self.chat_ui.open = False
                self.chat_ui.text = ""
                return True
            if self.inv_ui.open:
                self.inv_ui.open = False
                return True
            if self.npc_dialog.open:
                self.npc_dialog.close()
                return True
            if self.quest_ui.open:
                self.quest_ui.open = False
                return True
            if self.world_map.open:
                self.world_map.open = False
                return True
            if self.trade_ui.open:
                self.trade_ui.open = False
                return True
        return False

    # ══ actualización ════════════════════════════════════════════════════
    def update(self, dt):
        dt = min(dt, 0.05)
        self.fps = self.fps * 0.95 + (1.0 / max(dt, 1e-3)) * 0.05
        self.gamepad.poll(self.gamepad_binds)
        if sys.platform == "emscripten" or "pygbag" in sys.modules:
            try:
                import platform
                win = getattr(platform, "window", None)
                if win:
                    win.__faithFsBtnActive = bool(self.show_controls)
            except Exception:
                pass
        if self.show_controls:
            self.options_ui.poll_gamepad(self.gamepad)
            if not self.options_ui.listening_action:
                self._update_gamepad_pointer(dt)
            return
        if self._update_gamepad_pointer(dt):
            return
        if self.state == "title":
            self.bg_t += dt
            self.bg_level.t += dt
            self.bg_level.ensure(self.bg_t * 40, 0, 2, budget=4)
            self.title.update(dt)
            return
        if self.state == "auth":
            self.bg_t += dt
            self.bg_level.t += dt
            self.bg_level.ensure(self.bg_t * 40, 0, 2, budget=4)
            if self.auth_menu:
                self.auth_menu.update(dt)
            if self._mp_future and self._mp_future.done():
                fut = self._mp_future
                act = self._mp_action
                self._mp_future = None
                self._mp_action = None
                if self.auth_menu:
                    self.auth_menu.busy = False
                try:
                    res = fut.result()
                    if res and res.get("access_token"):
                        user = res.get("user") or {}
                        meta = user.get("user_metadata") or {}
                        nick = meta.get("nickname") or self.profile["nickname"]
                        self.profile["auth_email"] = user.get("email") or self.auth_menu.email_box.text.strip().lower()
                        self.profile["auth_user_id"] = user.get("id") or ""
                        self.profile["access_token"] = res["access_token"]
                        self.profile["refresh_token"] = res.get("refresh_token") or ""
                        self.net_client.access_token = self.profile["access_token"]
                        self.net_client.refresh_token = self.profile["refresh_token"]
                        self.profile["nickname"] = nick
                        net_config.save_player_profile(self.profile["player_id"], nick, self.profile)
                        self.open_multiplayer()
                    elif act == "signup":
                        self.auth_menu.set_status("Cuenta creada. Revisa tu correo para confirmarla e inicia sesión.", S.C_GOOD)
                except Exception as ex:
                    if self.auth_menu:
                        self.auth_menu.set_status(_friendly_net_error(ex), S.C_BAD)
            return
        if self.state == "multiplayer":
            self.bg_t += dt
            self.bg_level.t += dt
            self.bg_level.ensure(self.bg_t * 40, 0, 2, budget=4)
            if self.mp_menu:
                self.mp_menu.update(dt)
            if self._mp_list_future and self._mp_list_future.done():
                lf = self._mp_list_future
                self._mp_list_future = None
                try:
                    rooms, gen_players = lf.result()
                    if self.mp_menu:
                        saved = net_config.load_saved_rooms(net_config.account_storage_key(self.profile))
                        self.mp_menu.set_rooms(rooms, gen_players, saved)
                        if not self.mp_menu.busy:
                            self.mp_menu.set_status("Conectado a Supabase · Salas actualizadas.", S.C_GOOD)
                except Exception as ex:
                    if self.mp_menu and not self.mp_menu.busy:
                        self.mp_menu.set_status(_friendly_net_error(ex), S.C_BAD)
            if self._mp_future and self._mp_future.done():
                fut = self._mp_future
                act = self._mp_action
                self._mp_future = None
                self._mp_action = None
                if self.mp_menu:
                    self.mp_menu.busy = False
                try:
                    res = fut.result()
                    if act == "list" and self.mp_menu:
                        saved = net_config.load_saved_rooms(net_config.account_storage_key(self.profile))
                        self.mp_menu.set_rooms(res, saved_rooms=saved)
                        self.mp_menu.set_status("Salas actualizadas.", S.C_GOOD)
                    elif act == "join":
                        self._start_multiplayer_world(res)
                except Exception as ex:
                    if self.mp_menu:
                        self.mp_menu.set_status(_friendly_net_error(ex), S.C_BAD)
            return
        if self.state == "paused":
            self.pause_menu.update(dt)
            return
        self._update_fade(dt)
        p = self.player
        if self.state == "dead":
            self.death_t += dt
            p.update(dt, self.level, (0, 0), False)
            self.level.update(dt, p, self.level_darkness(), self.day)
            self._update_camera(dt)
            self._fx_decay(dt)
            return
        self.elapsed += dt
        self.touch.ensure_enabled_if_mobile()
        self.touch.update(dt, self)
        gp = self.gamepad
        if gp.just_pressed:
            if self.inv_ui.open:
                if gp.just_pressed & {"inventory", "pause", "dash"}:
                    self.inv_ui.close(self)
            elif self.quest_ui.open:
                if gp.just_pressed & {"quests", "pause", "dash"}:
                    self.quest_ui.open = False
            elif self.world_map.open:
                if gp.just_pressed & {"map", "pause", "dash"}:
                    self.world_map.open = False
            elif self.trade_ui.open:
                if gp.just_pressed & {"trade", "pause", "dash"}:
                    self.trade_ui.open = False
            elif self.npc_dialog.open:
                if gp.just_pressed & {"interact", "pause", "dash"}:
                    self.npc_dialog.close()
            elif not self.chat_ui.open and not self.fade_job:
                if "pause" in gp.just_pressed:
                    self.state = "paused"
                elif "inventory" in gp.just_pressed:
                    self.inv_ui.show(self)
                elif "quests" in gp.just_pressed:
                    self.quest_ui.toggle()
                elif "map" in gp.just_pressed:
                    self.world_map.toggle()
                elif "trade" in gp.just_pressed:
                    self.trade_ui.toggle()
                elif "chat" in gp.just_pressed and self.mp_session:
                    self.chat_ui.toggle_or_prompt(self.mp_session)
                elif "interact" in gp.just_pressed:
                    self.interact()
                elif "eat" in gp.just_pressed:
                    p.eat_held()
                elif "dash" in gp.just_pressed:
                    p.dash()
                elif "drop" in gp.just_pressed:
                    self._drop_held()
                elif "slot_prev" in gp.just_pressed:
                    p.inv.scroll(-1)
                elif "slot_next" in gp.just_pressed:
                    p.inv.scroll(1)
        keys = pygame.key.get_pressed()
        mv = [0.0, 0.0]
        if not self.inv_ui.open and not self.chat_ui.open and not self.npc_dialog.open and not self.quest_ui.open and not self.world_map.open and not self.trade_ui.open and not self.fade_job:
            kb = self.keybinds
            if keys[kb["left"]] or keys[pygame.K_LEFT]: mv[0] -= 1
            if keys[kb["right"]] or keys[pygame.K_RIGHT]: mv[0] += 1
            if keys[kb["up"]] or keys[pygame.K_UP]: mv[1] -= 1
            if keys[kb["down"]] or keys[pygame.K_DOWN]: mv[1] += 1
            if self.touch.enabled and (self.touch.move_vector[0] != 0 or self.touch.move_vector[1] != 0):
                mv[0] += self.touch.move_vector[0]
                mv[1] += self.touch.move_vector[1]
            if gp.move[0] != 0.0 or gp.move[1] != 0.0:
                mv[0] += gp.move[0]
                mv[1] += gp.move[1]
        run = bool(keys[self.keybinds["run"]] or keys[pygame.K_RSHIFT]) or (self.touch.enabled and self.touch.is_running) or ("run" in gp.held_actions)
        buttons = pygame.mouse.get_pressed()
        mx, my = pygame.mouse.get_pos()
        wx, wy = mx + self.cam[0], my + self.cam[1]
        block = bool(buttons[2]) and not self.inv_ui.open
        p.update(dt, self.level, tuple(mv), run, block)
        if "attack" in gp.held_actions and not self.inv_ui.open and not self.chat_ui.open and not self.npc_dialog.open and not self.quest_ui.open and not self.world_map.open and not self.trade_ui.open and not self.fade_job:
            if gp.aim[0] != 0.0 or gp.aim[1] != 0.0 or self.gp_cursor_active:
                awx, awy = self.gp_cursor[0] + self.cam[0], self.gp_cursor[1] + self.cam[1]
            elif self.focus and self.focus[0] in ("object", "struct") and self.focus[1]:
                fo = self.focus[1]
                awx, awy = (fo.center() if self.focus[0] == "struct" else (fo.x, fo.y - 14))
            else:
                awx, awy = p.x + p.fx * 50, p.y - 14 + p.fy * 50
            p.use(self.level, awx, awy)
        # Ataque continuo por ratón exclusivo para modo escritorio / PC sin táctil.
        # En modo táctil, el ataque se gestiona con el botón ATACAR o toques directos fuera de controles.
        if not self.touch.enabled:
            if buttons[0] and not self.inv_ui.open and not self.fade_job and not getattr(self, "_click_consumed", False):
                if not any(hotbar_rect(i).collidepoint((mx, my)) for i in range(S.HOTBAR_SLOTS)):
                    p.use(self.level, wx, wy)
            if not buttons[0]:
                self._click_consumed = False
        snow = (not self.level.is_cave) and self.overworld.biome(p.x, p.y) == "snow"
        self.weather.update(dt, self.level.outdoors, snow, elapsed=self.elapsed, seed=self.seed)
        dark = self.level_darkness()
        self.level.update(dt, p, dark, self.day)
        if not self.level.is_cave:
            for npc in self.npcs:
                npc.update(dt)
        if self.mp_session:
            self.mp_session.update(dt, self)
        self.hud.update(dt, p)
        self.hud.minimap.update(self.level, int(p.x // TS), int(p.y // TS), dt)
        if self._frame_i % 2 == 0:
            self.compute_focus()
        self._frame_i = getattr(self, "_frame_i", 0) + 1
        self._update_camera(dt)
        self._fx_decay(dt)
        self._events(dark)
        self.autosave_t -= dt
        if self.autosave_t <= 0:
            self.autosave_t = S.AUTOSAVE_SECONDS
            self.save_game(silent=True)

    def _fx_decay(self, dt):
        self.shake_amt = max(0.0, self.shake_amt - dt * 22)
        self.flash_a = max(0.0, self.flash_a - dt * 260)

    def _events(self, dark):
        if self.level.is_cave:
            return
        night = dark > 110
        if night and not self.was_night:
            self.hud.show_banner("Anochece", "Los no-muertos salen de sus tumbas", 3.0)
        elif not night and self.was_night:
            self.hud.show_banner(f"Día {self.day}", "Amanece. El sol los quema.", 3.0)
        self.was_night = night

    def _update_camera(self, dt):
        p = self.player
        if self.touch.enabled:
            look_x = p.fx * 20.0
            look_y = p.fy * 20.0
        else:
            mx, my = pygame.mouse.get_pos()
            look_x = (mx - S.SCREEN_W / 2) * 0.10
            look_y = (my - S.SCREEN_H / 2) * 0.10
        tx = p.x - S.SCREEN_W / 2 + look_x
        ty = p.y - 24 - S.SCREEN_H / 2 + look_y
        k = 1 - math.exp(-dt * 9.0)
        self.cam[0] += (tx - self.cam[0]) * k
        self.cam[1] += (ty - self.cam[1]) * k

    # ══ dibujo ═══════════════════════════════════════════════════════════
    def set_mouse_visible(self, visible):
        if getattr(self, "mouse_visible", None) != visible:
            self.mouse_visible = visible
            try:
                pygame.mouse.set_visible(visible)
            except Exception:
                pass

    def draw(self):
        scr = self.screen
        if self.state == "title":
            self._draw_title(scr)
        elif self.state == "auth":
            self._draw_auth(scr)
        elif self.state == "multiplayer":
            self._draw_multiplayer(scr)
        else:
            self._draw_world(scr)
            if self.state == "dead":
                menus.draw_death(scr, self.player, self.day, self.death_t, self.grave_msg, touch_enabled=self.touch.enabled)
            elif self.state == "paused":
                self.pause_menu.draw(scr)
        if self.show_controls:
            self.options_ui.draw(scr)
        if self.show_lore:
            menus.draw_lore(scr)
        if self.fade > 0:
            self._fade_surface.fill((0, 0, 0))
            self._fade_surface.set_alpha(int(255 * self.fade))
            scr.blit(self._fade_surface, (0, 0))
        if self.debug and self.state not in ("title", "auth", "multiplayer"):
            self._draw_debug(scr)
        # Gestión y dibujado de cursor en PC
        if not self.touch.enabled:
            in_menu = (self.state in ("title", "auth", "multiplayer", "paused") or self.show_controls or self.show_lore
                       or self.inv_ui.open or self.npc_dialog.open or self.quest_ui.open or self.world_map.open or self.trade_ui.open
                       or (self.player and self.player.dead))
            if in_menu:
                self.set_mouse_visible(True)
            else:
                self.set_mouse_visible(False)
                self.hud.draw_cursor(scr, self._cursor_active())
        if self.gp_cursor_active and self.gamepad.connected_name:
            gx, gy = int(self.gp_cursor[0]), int(self.gp_cursor[1])
            pygame.draw.circle(scr, (20, 24, 34), (gx, gy), 10, 3)
            pygame.draw.circle(scr, S.C_GOLD, (gx, gy), 8, 2)
            pygame.draw.circle(scr, (255, 255, 255), (gx, gy), 3)

    def _draw_menu_bg(self, scr):
        lv = self.bg_level
        cx, cy = self.bg_t * 40 - S.SCREEN_W / 2, -S.SCREEN_H / 2 + math.sin(self.bg_t * 0.2) * 60
        lv.draw(scr, cx, cy)
        col, dk = lighting.ambient(0.33)
        self.lighting.render(scr, cx, cy, col, dk, [], use_vignette=False)

    def _draw_title(self, scr):
        self._draw_menu_bg(scr)
        self.title.draw(scr)

    def _draw_auth(self, scr):
        self._draw_menu_bg(scr)
        if self.auth_menu:
            self.auth_menu.draw(scr)

    def _draw_multiplayer(self, scr):
        self._draw_menu_bg(scr)
        if self.mp_menu:
            self.mp_menu.draw(scr)

    def _draw_world(self, scr):
        p = self.player
        sh = self.shake_amt
        ox = random.uniform(-sh, sh) if sh > 0.2 else 0
        oy = random.uniform(-sh, sh) if sh > 0.2 else 0
        cx, cy = int(self.cam[0] + ox), int(self.cam[1] + oy)
        lv = self.level
        draw_entities = [p] + (self.mp_session.active_remotes(lv) if self.mp_session else [])
        if not lv.is_cave:
            for npc in self.npcs:
                # Envolver draw para pasar self.quests sin cambiar la firma de Level.draw
                draw_entities.append(_NPCDrawProxy(npc, self.quests))
        lv.draw(scr, cx, cy, draw_entities)
        # iluminación
        if lv.is_cave:
            amb, dark = S.CAVE_AMBIENT, S.CAVE_DARK
        else:
            amb, dark = lighting.ambient(self.time_frac)
            dark += self.weather.intensity * 26
            k = 1.0 - self.weather.intensity * 0.12
            amb = (int(amb[0] * k), int(amb[1] * k), int(amb[2] * k))
        lights = lv.collect_lights(cx, cy)
        t = lv.t
        held = p.inv.held_id()
        r0 = 210 if lv.is_cave else (165 if dark > 90 else 0)
        if r0:
            lights.append((p.x, p.y - 26, r0, 215, (255, 196, 130)))
        if held == "torch":
            f = 1 + 0.06 * math.sin(t * 9) + 0.04 * math.sin(t * 23)
            lights.append((p.x + p.fx * 10, p.y - 28, 270 * f, 215, (255, 190, 110)))
        self.lighting.render(scr, cx, cy, amb, dark, lights)
        lv.fx.draw_texts(scr, cx, cy)
        self.weather.draw(scr)
        if self.flash_a > 0 and self.flash_col:
            self._flash_surface.fill((*self.flash_col, int(self.flash_a)))
            scr.blit(self._flash_surface, (0, 0))
        if self.state != "dead":
            self._draw_target_marker(scr, cx, cy)
            self.hud.draw(scr, self)
            if self.mp_session:
                rname = self.mp_session.room.get("name", "Sala")
                rcode = self.mp_session.room.get("code", "")
                badge = f"{rname} [{rcode}] · {self.mp_session.status_text}"
                W.text(scr, badge, (S.SCREEN_W // 2, 10), 20, (170, 230, 255), "midtop")
                self.chat_ui.draw(scr, self.mp_session.chat_messages, is_apk=self.touch.is_apk)
            q_hint = (
                KB.gamepad_btn_label(self.gamepad_binds.get("quests", 12)).split(" (")[0]
                if self.gamepad.connected_name
                else KB.key_label(self.keybinds.get("quests", pygame.K_j))
            )
            menus.draw_active_quests_hud(scr, self.quests, is_apk=self.touch.is_apk, key_hint=q_hint)
            if self.inv_ui.open:
                self.inv_ui.draw(scr, self, 1 / 60.0)
            if self.npc_dialog.open:
                self.npc_dialog.draw(scr, self)
            if self.quest_ui.open:
                self.quest_ui.draw(scr, self)
            if self.world_map.open:
                self.world_map.draw(scr, self)
            if self.trade_ui.open:
                self.trade_ui.draw(scr, self)
            if self.touch.enabled:
                self.touch.draw(scr, self)
        else:
            pass

    def _cursor_active(self):
        if self.inv_ui.open or self.state != "play":
            return False
        mx, my = pygame.mouse.get_pos()
        wx, wy = mx + self.cam[0], my + self.cam[1]
        p = self.player
        for o in self.level.objects_near(wx, wy, 40):
            if o.spec["hp"] > 0 and not o.interactive and math.hypot(o.x - p.x, o.y - p.y) < 130:
                return True
        for m in self.level.mobs:
            bx, by = m.body_pos()
            if math.hypot(bx - wx, by - wy) < m.hit_radius + 10:
                return True
        return False

    def _draw_target_marker(self, scr, cx, cy):
        if self.inv_ui.open or not self.focus:
            return
        kind, o = self.focus
        if kind == "water":
            return
        if kind == "npc":
            x, y = o.x, o.y - 68
        elif kind == "struct":
            x, y = o.center()
            y -= 46
        else:
            x, y = o.x, o.y - 70
        bob = math.sin(self.level.t * 6) * 3
        sx, sy = int(x - cx), int(y - cy + bob)
        pygame.draw.polygon(scr, (0, 0, 0), [(sx - 9, sy - 1), (sx + 9, sy - 1), (sx, sy + 11)])
        pygame.draw.polygon(scr, S.C_GOLD, [(sx - 7, sy), (sx + 7, sy), (sx, sy + 8)])

    def _draw_debug(self, scr):
        p = self.player
        lv = self.level
        lines = [f"FPS {self.fps:5.1f}", f"pos {p.x / TS:7.1f}, {p.y / TS:7.1f}  tile {lv.tile(int(p.x // TS), int(p.y // TS))}",
                 f"chunks {len(lv.chunks)}  mobs {len(lv.mobs)}  drops {len(lv.drops)}  particulas {len(lv.fx.p)}",
                 f"hora {lighting.clock_text(self.time_frac)}  dia {self.day}  semilla {self.seed}"]
        for i, l in enumerate(lines):
            W.text(scr, l, (230, 92 + i * 22), 22, (180, 255, 180))

    # ══ bucle ════════════════════════════════════════════════════════════
    def run(self):
        while self.running:
            dt = self.clock.tick(S.FPS) / 1000.0
            for e in pygame.event.get():
                self.handle_event(e)
            self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()

    async def run_async(self):
        import asyncio
        while self.running:
            dt = self.clock.tick(S.FPS) / 1000.0
            for e in pygame.event.get():
                self.handle_event(e)
            self.update(dt)
            self.draw()
            pygame.display.flip()
            await asyncio.sleep(0)
        pygame.quit()
