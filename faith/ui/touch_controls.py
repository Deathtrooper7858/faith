"""Controles táctiles en pantalla para móviles (Android / Touchscreens).
Soporta multi-touch nativo con FINGERDOWN/UP/MOTION y ratón para pruebas."""
import math
import os
import sys
import time
import pygame
from .. import settings as S
from . import widgets as W

def finger_pos(e):
    """Convierte coordenadas FINGERDOWN/MOTION/UP (normalizadas 0..1 o píxeles) a coordenadas de pantalla."""
    ex = getattr(e, "x", 0.0)
    ey = getattr(e, "y", 0.0)
    px = int(ex * S.SCREEN_W) if ex <= 1.0 else int(ex)
    py = int(ey * S.SCREEN_H) if ey <= 1.0 else int(ey)
    return (max(0, min(S.SCREEN_W - 1, px)), max(0, min(S.SCREEN_H - 1, py)))


def is_mobile_or_apk_platform() -> bool:
    """Detecta si el juego corre en APK Android o en un navegador móvil/tablet (excluyendo navegadores de PC)."""
    # 1. Plataforma Android nativa o python-for-android
    if sys.platform == "android" or hasattr(sys, "getandroidapilevel"):
        return True
    if any(k in os.environ for k in ("ANDROID_ARGUMENT", "ANDROID_ENTRYPOINT", "ANDROID_BOOTLOGO", "FAITH_APK")):
        return True
    # 2. Pygbag / WebAssembly en navegador móvil o WebView del APK
    if sys.platform == "emscripten" or "pygbag" in sys.modules:
        try:
            import platform
            window = getattr(platform, "window", None)
            if window:
                try:
                    res = window.eval(
                        "Boolean(window.IS_FAITH_MOBILE || window.IS_FAITH_APK || "
                        "(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform()) || "
                        "/Android|iPhone|iPad|iPod|Mobile|FaithAPK/i.test(navigator.userAgent) || "
                        "((navigator.maxTouchPoints||0) > 1 && /Macintosh/i.test(navigator.userAgent)) || "
                        "((navigator.maxTouchPoints||0) > 0 && window.matchMedia && window.matchMedia('(pointer: coarse)').matches))"
                    )
                    if res:
                        return True
                except Exception:
                    pass
                if getattr(window, "IS_FAITH_MOBILE", False) or getattr(window, "IS_FAITH_APK", False):
                    return True
                cap = getattr(window, "Capacitor", None)
                if cap:
                    is_native = getattr(cap, "isNativePlatform", None)
                    if callable(is_native) and is_native():
                        return True
                    plat = getattr(cap, "getPlatform", None)
                    if callable(plat) and plat() == "android":
                        return True
                nav = getattr(window, "navigator", None)
                if nav:
                    ua = str(getattr(nav, "userAgent", "")).lower()
                    if any(tok in ua for tok in ("faithapk", "android", "iphone", "ipad", "ipod", "mobile")):
                        return True
                    if getattr(nav, "maxTouchPoints", 0) > 1 and "macintosh" in ua:
                        return True
        except Exception:
            pass
    # En PC (Windows, macOS, Linux de escritorio) no se activa automáticamente
    return False


def is_apk_platform() -> bool:
    return is_mobile_or_apk_platform()


IS_APK = is_apk_platform()


class TouchControls:
    def __init__(self):
        # Los controles táctiles en pantalla son EXCLUSIVOS de la versión APK
        self.is_apk = is_apk_platform()
        self.enabled = self.is_apk
        self.visible = self.is_apk
        self._user_disabled = False
        
        # Joystick analógico virtual (compacto y translúcido para no tapar el juego)
        self.joy_center = (118, S.SCREEN_H - 118)
        self.joy_radius = 68
        self.knob_radius = 28
        self.knob_pos = list(self.joy_center)
        self.joy_finger = None
        self.move_vector = [0.0, 0.0]
        self.is_running = False
        self._joy_sprint = False
        self.run_toggled = False

        # Dedos activos: finger_id -> {"btn": str or None, "pos": (x, y)}
        self.touches = {}

        # Botones de acción ubicados en los bordes para dejar el centro despejado
        self.buttons = [
            {"id": "attack", "pos": (S.SCREEN_W - 96, S.SCREEN_H - 104), "r": 44, "label": "ATACAR", "color": (210, 80, 80)},
            {"id": "interact", "pos": (S.SCREEN_W - 196, S.SCREEN_H - 104), "r": 35, "label": "USAR", "color": (90, 160, 230)},
            {"id": "dash", "pos": (S.SCREEN_W - 92, S.SCREEN_H - 208), "r": 33, "label": "ESQUIVA", "color": (220, 180, 70)},
            {"id": "eat", "pos": (S.SCREEN_W - 192, S.SCREEN_H - 196), "r": 29, "label": "COMER", "color": (100, 190, 120)},
            {"id": "run", "pos": (226, S.SCREEN_H - 76), "r": 28, "label": "CORRER", "color": (235, 165, 65)},
            {"id": "inv", "pos": (S.SCREEN_W - 56, 260), "r": 32, "label": "MOCHILA", "color": (160, 130, 200)},
            {"id": "quests", "pos": (S.SCREEN_W - 56, 336), "r": 28, "label": "MISIONES", "color": (230, 185, 90)},
            {"id": "trade", "pos": (S.SCREEN_W - 56, 404), "r": 26, "label": "TRADE", "color": (85, 205, 190)},
            {"id": "pause", "pos": (S.SCREEN_W - 44, 42), "r": 22, "label": "||", "color": (130, 140, 160)},
            {"id": "chat", "pos": (S.SCREEN_W - 100, 42), "r": 22, "label": "CHAT", "color": (90, 185, 225)},
            {"id": "map", "pos": (S.SCREEN_W - 156, 42), "r": 22, "label": "MAPA", "color": (120, 195, 130)},
            {"id": "options", "pos": (S.SCREEN_W - 212, 42), "r": 22, "label": "OPC", "color": (180, 150, 220)},
        ]
        
        # Botones presionados actualmente
        self.pressed = set()
        self.attack_held = False
        self.last_finger_time = 0.0
        self._last_inv_toggle = 0.0
        self._base_surf = None
        self._btn_surfs = {}

        if self.enabled:
            self._init_surfaces()

    def _init_surfaces(self):
        # Base joystick
        d = self.joy_radius * 2 + 10
        self._base_surf = pygame.Surface((d, d), pygame.SRCALPHA)
        c = self.joy_radius + 5
        pygame.draw.circle(self._base_surf, (20, 24, 38, 85), (c, c), self.joy_radius)
        pygame.draw.circle(self._base_surf, (80, 90, 130, 135), (c, c), self.joy_radius, 2)

        # Knob joystick (activo vs inactivo)
        kd = self.knob_radius * 2 + 6
        kc = self.knob_radius + 3
        self._knob_active = pygame.Surface((kd, kd), pygame.SRCALPHA)
        pygame.draw.circle(self._knob_active, (255, 214, 92, 220), (kc, kc), self.knob_radius)
        pygame.draw.circle(self._knob_active, (255, 255, 255, 200), (kc, kc), self.knob_radius, 2)

        self._knob_idle = pygame.Surface((kd, kd), pygame.SRCALPHA)
        pygame.draw.circle(self._knob_idle, (140, 150, 180, 160), (kc, kc), self.knob_radius)
        pygame.draw.circle(self._knob_idle, (255, 255, 255, 200), (kc, kc), self.knob_radius, 2)

        # Botones de acción: pre-renderizar por estado
        self._btn_surfs = {}
        for btn in self.buttons:
            bid = btn["id"]
            for is_down in (False, True):
                for is_focus in ((False, True) if bid == "interact" else (False,)):
                    col = btn["color"]
                    br = btn["r"]
                    if is_focus:
                        col = (60, 230, 120)
                        br = int(br * 1.1)
                    bd = br * 2 + 8
                    bc = br + 4
                    bsurf = pygame.Surface((bd, bd), pygame.SRCALPHA)
                    fill_a = 185 if is_down else 95
                    fill_col = (*col[:3], fill_a)
                    edge_col = (255, 255, 255, 220) if is_down else (*col[:3], 170)
                    pygame.draw.circle(bsurf, fill_col, (bc, bc), br)
                    pygame.draw.circle(bsurf, edge_col, (bc, bc), br, 3 if is_down else 2)
                    self._btn_surfs[(bid, is_down, is_focus)] = (bsurf, br)

    def ensure_enabled_if_mobile(self):
        if not self._user_disabled and not self.enabled and is_mobile_or_apk_platform():
            self.is_apk = True
            self.enabled = True
            self.visible = True
            if self._base_surf is None:
                self._init_surfaces()

    def register_finger_event(self, e):
        """Registra cualquier evento táctil nativo para filtrar ratones sintéticos posteriores."""
        if hasattr(pygame, "FINGERDOWN") and e.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            self.last_finger_time = time.time()
            return True
        return False

    def is_synthetic_mouse(self, e):
        """Devuelve True solo si hubo un FINGER* nativo reciente, para no bloquear WebViews que solo emiten MOUSEBUTTONDOWN(touch=True)."""
        if getattr(e, "gp_synth", False):
            return False
        if e.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            return False
        return bool(self.last_finger_time > 0.0 and (time.time() - self.last_finger_time < 0.45))

    def handle_event(self, e, game):
        if getattr(e, "gp_synth", False):
            return False
        if not self.enabled:
            is_touch_ev = (
                (hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN)
                or (e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "touch", False))
            )
            if (not self._user_disabled and is_touch_ev
                    and (sys.platform == "emscripten" or "pygbag" in sys.modules or sys.platform == "android")):
                self.is_apk = True
                self.enabled = True
                self.visible = True
                if self._base_surf is None:
                    self._init_surfaces()
            else:
                return False

        # Registrar eventos táctiles nativos
        self.register_finger_event(e)

        # Filtrar y consumir eventos de ratón sintéticos generados por toques para evitar dobles clics
        if self.is_synthetic_mouse(e):
            return True

        # Si alguna interfaz está abierta o juego en pausa, no capturar controles de movimiento
        if (game.state != "play" or game.inv_ui.open or game.npc_dialog.open
                or game.quest_ui.open or game.world_map.open or getattr(game, "trade_ui", None) and game.trade_ui.open):
            return False

        # Eventos Multi-Touch nativos
        if hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            return self._on_touch_down(e.finger_id, finger_pos(e), game)
        elif hasattr(pygame, "FINGERMOTION") and e.type == pygame.FINGERMOTION:
            return self._on_touch_motion(e.finger_id, finger_pos(e), game)
        elif hasattr(pygame, "FINGERUP") and e.type == pygame.FINGERUP:
            return self._on_touch_up(e.finger_id, finger_pos(e), game)
        # Respaldo para WebViews de Android que emiten MOUSEBUTTONDOWN en lugar de FINGERDOWN
        elif e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            return self._on_touch_down(-1, e.pos, game)
        elif e.type == pygame.MOUSEMOTION and -1 in self.touches:
            return self._on_touch_motion(-1, e.pos, game)
        elif e.type == pygame.MOUSEBUTTONUP and getattr(e, "button", 1) == 1 and -1 in self.touches:
            return self._on_touch_up(-1, e.pos, game)

        return False

    def _on_touch_down(self, fid, pos, game):
        # 1. Comprobar botones de acción (priorizando el botón más cercano con amplio margen táctil)
        best_btn = None
        best_dist = 1e9
        for btn in self.buttons:
            bx, by = btn["pos"]
            d = math.hypot(pos[0] - bx, pos[1] - by)
            hit_r = max(btn["r"] + 22, 54)
            if d <= hit_r and d < best_dist:
                best_btn = btn
                best_dist = d

        if best_btn:
            self.touches[fid] = {"type": "btn", "id": best_btn["id"]}
            self.pressed.add(best_btn["id"])
            self._trigger_button(best_btn["id"], game)
            return True

        # 2. Comprobar área izquierda para Joystick (respetando los slots de la hotbar que inician en x=390)
        if pos[0] < 380 and pos[1] > 200:
            self.joy_finger = fid
            self.touches[fid] = {"type": "joy"}
            self._update_joystick(pos)
            return True

        return False

    def _on_touch_motion(self, fid, pos, game):
        if fid == self.joy_finger:
            self._update_joystick(pos)
            return True
        return False

    def _on_touch_up(self, fid, pos, game):
        if fid == self.joy_finger:
            self.joy_finger = None
            self.move_vector = [0.0, 0.0]
            self.knob_pos = list(self.joy_center)
            self._joy_sprint = False
            self.is_running = self.run_toggled
            self.touches.pop(fid, None)
            return True

        t = self.touches.pop(fid, None)
        if t and t.get("type") == "btn":
            bid = t.get("id")
            self.pressed.discard(bid)
            if bid == "attack":
                self.attack_held = False
            return True

        return False

    def _update_joystick(self, pos):
        jx, jy = self.joy_center
        dx = pos[0] - jx
        dy = pos[1] - jy
        dist = math.hypot(dx, dy)
        if dist > 0:
            nx = dx / dist
            ny = dy / dist
        else:
            nx, ny = 0.0, 0.0

        # Limitar desplazamiento del knob
        clamped_dist = min(dist, self.joy_radius)
        self.knob_pos = [jx + nx * clamped_dist, jy + ny * clamped_dist]

        # Vector normalizado con zona muerta
        deadzone = 12.0
        if dist > deadzone:
            factor = min(1.0, (dist - deadzone) / (self.joy_radius - deadzone))
            self.move_vector = [nx * factor, ny * factor]
            # Si se estira a más del 82 %, corre automáticamente
            self._joy_sprint = factor > 0.82
        else:
            self.move_vector = [0.0, 0.0]
            self._joy_sprint = False
        self.is_running = self._joy_sprint or self.run_toggled

    def is_touch_in_controls(self, pos):
        if not self.enabled or not self.visible:
            return False
        # 1. Zona joystick (área inferior izquierda, sin pisar la hotbar)
        if pos[0] < 380 and pos[1] > 200:
            return True
        # 2. Toda la zona de botones de acción en la esquina inferior derecha
        if pos[0] > S.SCREEN_W * 0.65 and pos[1] > S.SCREEN_H * 0.42:
            return True
        # 3. Zona del botón de mochila y margen derecho
        if pos[0] > S.SCREEN_W - 160 and 240 <= pos[1] <= 420:
            return True
        # 4. Zona del botón pausa (esquina superior junto al reloj)
        if pos[0] < 300 and pos[1] < 100:
            return True
        # 5. Comprobar botones individuales con amplio margen
        for btn in self.buttons:
            bx, by = btn["pos"]
            if math.hypot(pos[0] - bx, pos[1] - by) <= max(btn["r"] + 24, 56):
                return True
        return False

    def _trigger_button(self, bid, game):
        p = game.player
        if not p:
            return
        if bid == "attack":
            self.attack_held = True
            # Usar objeto hacia el objetivo enfocado o hacia donde mira el jugador
            if game.focus and game.focus[0] in ("object", "struct") and game.focus[1]:
                fo = game.focus[1]
                wx, wy = (fo.center() if game.focus[0] == "struct" else (fo.x, fo.y - 14))
            else:
                wx = p.x + p.fx * 50
                wy = p.y - 14 + p.fy * 50
            p.use(game.level, wx, wy)
        elif bid == "interact":
            game.interact()
        elif bid == "dash":
            p.dash()
        elif bid == "run":
            self.run_toggled = not self.run_toggled
            self.is_running = self._joy_sprint or self.run_toggled
        elif bid == "eat":
            p.eat_held()
        elif bid == "options":
            game.show_controls = True
        elif bid == "inv":
            now = time.time()
            if now - getattr(self, "_last_inv_toggle", 0.0) > 0.3:
                self._last_inv_toggle = now
                if game.inv_ui.open:
                    game.inv_ui.close(game)
                else:
                    game.inv_ui.show(game)
        elif bid == "pause":
            game.state = "paused"
        elif bid == "quests":
            if getattr(game, "quest_ui", None):
                game.quest_ui.toggle()
        elif bid == "trade":
            if getattr(game, "trade_ui", None):
                game.trade_ui.toggle()
        elif bid == "map":
            if getattr(game, "world_map", None):
                game.world_map.toggle()
        elif bid == "chat":
            if getattr(game, "mp_session", None) and getattr(game, "chat_ui", None):
                game.chat_ui.toggle_or_prompt(game.mp_session)

    def update(self, dt, game):
        if not self.enabled or game.state != "play" or game.inv_ui.open:
            return

        # Si el botón de ataque sigue presionado, mantener uso continuo
        if "attack" in self.pressed or self.attack_held:
            p = game.player
            if p and not game.inv_ui.open and not game.fade_job:
                if game.focus and game.focus[0] in ("object", "struct") and game.focus[1]:
                    fo = game.focus[1]
                    wx, wy = (fo.center() if game.focus[0] == "struct" else (fo.x, fo.y - 14))
                else:
                    wx = p.x + p.fx * 50
                    wy = p.y - 14 + p.fy * 50
                p.use(game.level, wx, wy)

    def draw(self, surf, game):
        if not self.enabled or not self.visible:
            return
        if game.state != "play":
            return
        if game.inv_ui.open:
            inv_btn = next((b for b in self.buttons if b["id"] == "inv"), None)
            if inv_btn:
                bx, by = inv_btn["pos"]
                br = inv_btn["r"]
                pygame.draw.circle(surf, (190, 50, 50), (bx, by), br)
                pygame.draw.circle(surf, (255, 255, 255), (bx, by), br, 3)
                W.text(surf, "CERRAR", (bx, by), 16, (255, 255, 255), "center")
            return

        # ── 1. Dibujar Joystick ──────────────────────────────────────────
        jx, jy = self.joy_center
        surf.blit(self._base_surf, (jx - self.joy_radius - 5, jy - self.joy_radius - 5))
        if self.joy_finger is not None:
            kx, ky = self.knob_pos
            pygame.draw.line(surf, (255, 214, 92, 160), (jx, jy), (int(kx), int(ky)), 2)

        # Knob central
        kx, ky = int(self.knob_pos[0]), int(self.knob_pos[1])
        knob_surf = self._knob_active if self.joy_finger is not None else self._knob_idle
        surf.blit(knob_surf, (kx - self.knob_radius - 3, ky - self.knob_radius - 3))

        # Indicador de sprint si está activo
        if self.is_running:
            W.text(surf, "CORRIENDO", (jx, jy - self.joy_radius - 16), 18, (255, 214, 92), "center")

        # ── 2. Dibujar Botones de Acción ────────────────────────────────
        for btn in self.buttons:
            bid = btn["id"]
            bx, by = btn["pos"]
            is_down = bid in self.pressed or (bid == "run" and self.run_toggled)
            is_focus = (bid == "interact" and bool(game.focus))

            cached = self._btn_surfs.get((bid, is_down, is_focus))
            if cached:
                btn_surf, br = cached
                surf.blit(btn_surf, (bx - br - 4, by - br - 4))

            # Texto del botón
            txt_col = (255, 255, 255) if is_down else S.C_TEXT
            font_size = 18 if len(btn["label"]) > 6 else 20
            W.text(surf, btn["label"], (bx, by), font_size, txt_col, "center")
