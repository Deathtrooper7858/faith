"""Menú principal, pausa, controles y pantalla de muerte."""
import math
import pygame
from .. import audio, settings as S
from . import widgets as W
from .touch_controls import finger_pos

CONTROLS = [
    ("W A S D", "Moverse"), ("Shift", "Correr (gasta energía)"), ("Espacio", "Esquivar con impulso"),
    ("Clic izq.", "Usar objeto: golpear, atacar, disparar, comer, colocar"),
    ("Clic der.", "Guardia con escudo equipado"),
    ("E", "Interactuar: cofres, mesas, camas, puertas, agua, cuevas"),
    ("1 - 8 / Rueda", "Elegir objeto de la barra rápida"),
    ("I / Tab", "Inventario y fabricación"), ("R", "Ordenar inventario / cofre"),
    ("F", "Comer o beber lo que llevas en la mano"),
    ("Q", "Soltar el objeto en mano"), ("M", "Silenciar / activar sonido"),
    ("F3", "Datos de depuración"), ("F11", "Pantalla completa"), ("Esc", "Pausa"),
]
TIPS = ["Corta árboles con las manos para empezar; el hacha es mucho más rápida.",
        "Los no-muertos arden bajo el sol: refúgiate o pelea al amanecer.",
        "Las cuevas guardan hierro y oro, pero también más peligros. Lleva antorchas.",
        "Cocina la carne en un horno: la cruda te hace daño.",
        "Una cama te permite dormir la noche y fijar tu punto de reaparición.",
        "Un escudo reduce el 70 % del daño frontal si mantienes el clic derecho."]


_dim_cache = {}


def _dim(alpha, color=(4, 6, 14)):
    key = (color, alpha)
    s = _dim_cache.get(key)
    if s is None:
        if len(_dim_cache) > 40:
            _dim_cache.clear()
        s = pygame.Surface((S.SCREEN_W, S.SCREEN_H), pygame.SRCALPHA)
        s.fill((*color, alpha))
        _dim_cache[key] = s
    return s


class Title:
    def __init__(self, has_save, on_new, on_continue, on_quit, on_controls, on_multiplayer=None, on_lore=None):
        cx = S.SCREEN_W // 2
        y = 286 if has_save else 306
        self.buttons = []
        if has_save:
            self.buttons.append(W.Button("Continuar (Local)", (cx - 160, y, 320, 44), on_continue))
            y += 52
        self.buttons.append(W.Button("Nueva partida (Local)", (cx - 160, y, 320, 44), on_new))
        y += 52
        if on_multiplayer:
            self.buttons.append(W.Button("Multijugador (En línea)", (cx - 160, y, 320, 44), on_multiplayer))
            y += 52
        self.buttons.append(W.Button("Opciones / Controles", (cx - 160, y, 320, 44), on_controls))
        y += 52
        if on_lore:
            self.buttons.append(W.Button("Historia / Lore", (cx - 160, y, 320, 44), on_lore))
            y += 52
        self.buttons.append(W.Button("Salir", (cx - 160, y, 320, 44), on_quit))
        self.t = 0.0

    def update(self, dt):
        self.t += dt
        m = pygame.mouse.get_pos()
        for b in self.buttons:
            b.update(dt, m)

    def event(self, e):
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if pos:
            for b in self.buttons:
                if b.click(pos):
                    audio.play("click")
                    return True
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_SPACE):
            self.buttons[0].cb()
            return True
        return False

    def draw(self, surf):
        surf.blit(_dim(135, (6, 8, 18)), (0, 0))
        cx = S.SCREEN_W // 2
        bob = math.sin(self.t * 1.6) * 4
        W.text(surf, "FAITH", (cx, 88 + bob), 124, (255, 226, 130), "midtop")
        W.text(surf, "OF SURVIVING", (cx, 198 + bob), 52, (236, 236, 244), "midtop")
        btn_h = len(self.buttons) * 52 + 24
        W.panel(surf, (cx - 186, 272, 372, btn_h), 220, 18)
        for b in self.buttons:
            b.draw(surf)
        tip = TIPS[int(self.t / 6) % len(TIPS)]
        W.text(surf, tip, (cx, S.SCREEN_H - 42), 22, S.C_DIM, "midbottom")
        W.text(surf, "v2.0 · Cross-Play", (S.SCREEN_W - 14, S.SCREEN_H - 10), 20, (120, 128, 160), "bottomright")


class Pause:
    def __init__(self, on_resume, on_save, on_controls, on_mute, on_title, on_touch=None, get_touch=None, is_apk=False):
        cx = S.SCREEN_W // 2
        self.on_touch = on_touch
        self.get_touch = get_touch
        self.is_apk = is_apk
        self.touch_btn = None
        y = 210
        self.buttons = [
            W.Button("Continuar", (cx - 150, y, 300, 46), on_resume),
            W.Button("Guardar partida", (cx - 150, y + 52, 300, 46), on_save),
            W.Button("Opciones / Controles", (cx - 150, y + 104, 300, 46), on_controls),
        ]
        next_y = y + 156
        if is_apk and on_touch:
            self.touch_btn = W.Button("Táctil: sí", (cx - 150, next_y, 300, 46), on_touch)
            self.buttons.append(self.touch_btn)
            next_y += 52
        self.mute_btn = W.Button("Sonido: sí", (cx - 150, next_y, 300, 46), on_mute)
        self.buttons.append(self.mute_btn)
        next_y += 52
        self.buttons.append(W.Button("Guardar y salir al menú", (cx - 150, next_y, 300, 46), on_title))

    def update(self, dt):
        if self.touch_btn and self.get_touch:
            self.touch_btn.label = f"Táctil: {'sí' if self.get_touch() else 'no'}"
        self.mute_btn.label = "Sonido: no" if audio.is_muted() else "Sonido: sí"
        m = pygame.mouse.get_pos()
        for b in self.buttons:
            b.update(dt, m)

    def event(self, e):
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if pos:
            for b in self.buttons:
                if b.click(pos):
                    audio.play("click")
                    return True
        return False

    def draw(self, surf):
        surf.blit(_dim(170, (4, 6, 14)), (0, 0))
        panel_h = 395 if self.touch_btn else 345
        W.panel(surf, (S.SCREEN_W // 2 - 190, 145, 380, panel_h), 235, 16)
        W.text(surf, "Pausa", (S.SCREEN_W // 2, 158), 48, S.C_GOLD, "midtop")
        for b in self.buttons:
            b.draw(surf)


def draw_controls(surf):
    surf.blit(_dim(200, (4, 6, 14)), (0, 0))
    w, h = 800, 56 + len(CONTROLS) * 36 + 60
    x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
    W.panel(surf, (x, y, w, h), 240, 16)
    W.text(surf, "Controles", (S.SCREEN_W // 2, y + 14), 46, S.C_GOLD, "midtop")
    for i, (k, d) in enumerate(CONTROLS):
        yy = y + 66 + i * 36
        W.panel(surf, (x + 30, yy, 190, 28), 220, 7, (96, 100, 140), (30, 33, 50), shadow=False)
        W.text(surf, k, (x + 125, yy + 14), 22, S.C_GOLD, "center")
        W.text(surf, d, (x + 238, yy + 5), 23, S.C_TEXT)
    W.text(surf, "Pulsa cualquier tecla o haz clic para volver", (S.SCREEN_W // 2, y + h - 14), 22, S.C_DIM, "midbottom")


def draw_death(surf, player, day, t, grave_msg, touch_enabled=False):
    a = min(1.0, t / 1.2)
    surf.blit(_dim(int(190 * a) // 4 * 4, (40, 0, 0)), (0, 0))
    if a < 0.5:
        return
    k = min(1.0, (a - 0.5) * 2)
    s = W.render("HAS MUERTO", 108, (230, 60, 60)).copy()
    s.set_alpha(int(255 * k))
    surf.blit(s, (S.SCREEN_W // 2 - s.get_width() // 2, 180))
    if k > 0.9:
        W.text(surf, f"Sobreviviste hasta el día {day}", (S.SCREEN_W // 2, 310), 34, S.C_TEXT, "midtop")
        st = player.stats
        W.text(surf, f"Enemigos derrotados: {st['kills']}   ·   Recursos reunidos: {st['mined']}   ·   Objetos fabricados: {st['crafted']}",
               (S.SCREEN_W // 2, 358), 24, S.C_DIM, "midtop")
        if grave_msg:
            W.text(surf, grave_msg, (S.SCREEN_W // 2, 394), 24, S.C_GOLD, "midtop")
        if int(t * 2) % 2 == 0:
            prompt = "Toca la pantalla o pulsa ENTER para reaparecer" if touch_enabled else "Pulsa ENTER para reaparecer"
            W.text(surf, prompt, (S.SCREEN_W // 2, 470), 34, S.C_GOLD, "midtop")


class VirtualKeyboard:
    """Teclado desplegable en pantalla para Correo, Contraseña, Apodo, Salas y Chat."""

    ROWS_LOWER = [
        list("1234567890-_"),
        list("qwertyuiop@"),
        list("asdfghjkl.!"),
        ["MAYUS", "z", "x", "c", "v", "b", "n", "m", ",", "?", "BORRAR"],
        ["LIMPIAR", "ESPACIO", "LISTO"],
    ]
    ROWS_UPPER = [
        list("1234567890-_"),
        list("QWERTYUIOP@"),
        list("ASDFGHJKL.!"),
        ["MAYUS", "Z", "X", "C", "V", "B", "N", "M", ",", "?", "BORRAR"],
        ["LIMPIAR", "ESPACIO", "LISTO"],
    ]

    def __init__(self):
        self.visible = False
        self.target = None
        self.on_change = None
        self.shift = False
        self.panel = pygame.Rect((S.SCREEN_W - 1060) // 2, S.SCREEN_H - 284, 1060, 276)
        self._keys = []  # [(Rect, label)]
        self._last_finger_ms = -1000

    def open_for(self, box, on_change=None):
        self.target = box
        self.on_change = on_change
        self.visible = True
        self._rebuild_keys()

    def close(self):
        self.visible = False
        self.target = None
        self.on_change = None

    def _rebuild_keys(self):
        self._keys = []
        rows = self.ROWS_UPPER if self.shift else self.ROWS_LOWER
        px, py, pw, _ = self.panel
        y = py + 40
        for ri, row in enumerate(rows):
            h = 41
            gap = 7
            if ri == 4:
                widths = [165, 520, 200]
                total_w = sum(widths) + gap * 2
                kx = px + (pw - total_w) // 2
                for lbl, kw in zip(row, widths):
                    self._keys.append((pygame.Rect(kx, y, kw, h), lbl))
                    kx += kw + gap
            else:
                widths = []
                for lbl in row:
                    if lbl == "MAYUS":
                        widths.append(110)
                    elif lbl == "BORRAR":
                        widths.append(122)
                    else:
                        widths.append(74)
                total_w = sum(widths) + gap * (len(row) - 1)
                kx = px + (pw - total_w) // 2
                for lbl, kw in zip(row, widths):
                    self._keys.append((pygame.Rect(kx, y, kw, h), lbl))
                    kx += kw + gap
            y += h + 5

    def handle_event(self, e):
        if not self.visible:
            return False
        pos = None
        if hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            self._last_finger_ms = pygame.time.get_ticks()
            pos = finger_pos(e)
        elif e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            if getattr(e, "touch", False) or (pygame.time.get_ticks() - self._last_finger_ms < 400):
                return self.panel.collidepoint(e.pos)
            pos = e.pos
        if not pos:
            return False
        if not self.panel.collidepoint(pos):
            return False
        if not self._keys:
            self._rebuild_keys()
        for r, lbl in self._keys:
            if r.collidepoint(pos):
                audio.play("click", 0.35)
                if lbl == "LISTO":
                    self.close()
                    return True
                if lbl == "MAYUS":
                    self.shift = not self.shift
                    self._rebuild_keys()
                    return True
                if self.target is not None:
                    if lbl == "BORRAR":
                        self.target.text = self.target.text[:-1]
                    elif lbl == "LIMPIAR":
                        self.target.text = ""
                    elif lbl == "ESPACIO":
                        if len(self.target.text) < self.target.max_len:
                            self.target.text += " "
                    else:
                        if len(self.target.text) < self.target.max_len:
                            self.target.text += lbl
                    if self.on_change:
                        self.on_change()
                return True
        return True

    def draw(self, surf):
        if not self.visible:
            return
        if not self._keys:
            self._rebuild_keys()
        W.panel(surf, self.panel, 248, 14, S.C_GOLD, (16, 18, 30))
        if self.target is not None:
            shown = ("*" * len(self.target.text)) if self.target.masked else self.target.text
            preview = shown if shown else self.target.placeholder
            col = S.C_TEXT if shown else S.C_DIM
            W.text(surf, f"{self.target.placeholder}: {preview}", (self.panel.x + 20, self.panel.y + 20), 20, col, "midleft")
        mp = pygame.mouse.get_pos()
        for r, lbl in self._keys:
            hov = r.collidepoint(mp)
            active = (lbl == "MAYUS" and self.shift)
            bg = (74, 82, 120) if active else (54, 60, 88) if hov else (32, 36, 54)
            edge = S.C_GOLD if (active or lbl == "LISTO") else (84, 92, 126)
            W.panel(surf, r, 235, 7, edge, bg, shadow=False)
            txt = "↑ Mayús" if lbl == "MAYUS" else "← Borrar" if lbl == "BORRAR" else "Espacio" if lbl == "ESPACIO" else lbl
            W.text(surf, txt, r.center, 20, S.C_GOLD if lbl == "LISTO" else S.C_TEXT, "center")


VIRTUAL_KB = VirtualKeyboard()


class _InputBox:
    """Campo de texto simple para el lobby multijugador."""

    def __init__(self, rect, placeholder="", text="", max_len=24, masked=False):
        self.rect = pygame.Rect(rect)
        self.placeholder = placeholder
        self.text = text
        self.max_len = max_len
        self.masked = masked
        self.focused = False

    def click(self, pos, open_kb=False, on_change=None):
        self.focused = self.rect.collidepoint(pos)
        if self.focused and open_kb:
            VIRTUAL_KB.open_for(self, on_change=on_change)
        return self.focused

    def key_event(self, e):
        if not self.focused or e.type != pygame.KEYDOWN:
            return False
        if e.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
            return True
        if e.key in (pygame.K_RETURN, pygame.K_TAB, pygame.K_ESCAPE):
            return False
        ch = getattr(e, "unicode", "")
        if ch and ch.isprintable() and len(self.text) < self.max_len:
            self.text += ch
            return True
        return False

    def draw(self, surf):
        border = S.C_GOLD if self.focused else (92, 98, 130)
        W.panel(surf, self.rect, 235, 8, border, (22, 24, 36), shadow=False)
        shown = ("*" * len(self.text)) if self.masked else self.text
        if shown:
            W.text(surf, shown, (self.rect.x + 10, self.rect.centery), 22, S.C_TEXT, "midleft")
        else:
            W.text(surf, self.placeholder, (self.rect.x + 10, self.rect.centery), 20, S.C_DIM, "midleft")


class MultiplayerMenu:
    """Lobby para elegir Servidor General, unirse a salas o crear una nueva."""

    def __init__(self, nickname, on_back, on_join_general, on_refresh, on_join_room, on_join_code, on_create_room, on_nick_change, on_logout=None, email=""):
        self.on_back = on_back
        self.on_join_general = on_join_general
        self.on_refresh = on_refresh
        self.on_join_room = on_join_room
        self.on_join_code = on_join_code
        self.on_create_room = on_create_room
        self.on_nick_change = on_nick_change
        self.on_logout = on_logout
        self.email = email

        self.px, self.py, self.pw, self.ph = (S.SCREEN_W - 980) // 2, 60, 980, 600
        x, y = self.px, self.py

        self.nick_box = _InputBox((x + 115, y + 66, 220, 38), "Tu apodo", nickname, 18)
        self.join_code_box = _InputBox((x + 540, y + 158, 175, 36), "Código (ej. ABC123)", "", 10)
        self.join_pw_box = _InputBox((x + 725, y + 158, 145, 36), "Clave (opc.)", "", 20, masked=True)

        self.new_name_box = _InputBox((x + 540, y + 305, 410, 36), "Nombre de tu sala", "", 28)
        self.new_seed_box = _InputBox((x + 540, y + 365, 195, 36), "Semilla (opcional)", "", 12)
        self.new_pw_box = _InputBox((x + 755, y + 365, 195, 36), "Clave privada (opc.)", "", 20, masked=True)

        self.inputs = [
            self.nick_box, self.join_code_box, self.join_pw_box,
            self.new_name_box, self.new_seed_box, self.new_pw_box,
        ]

        self.buttons = [
            W.Button("Servidor General", (x + 355, y + 64, 240, 42), self._click_general),
            W.Button("Actualizar", (x + 610, y + 64, 150, 42), on_refresh),
            W.Button("Volver", (x + 780, y + 64, 170, 42), on_back),
            W.Button("Entrar", (x + 880, y + 158, 70, 36), self._click_join_code),
            W.Button("Crear sala y entrar", (x + 540, y + 422, 410, 44), self._click_create),
        ]
        if on_logout:
            self.buttons.append(W.Button("Cerrar sesión", (x + 780, y + 16, 170, 34), on_logout))
        self.buttons.append(W.Button("Teclado", (x + 630, y + 16, 135, 34), self._toggle_kb))
        self.rooms = []
        self.room_buttons = []
        self.general_players = []
        self.status = "Listo para conectar"
        self.status_color = S.C_DIM
        self.busy = False

    def _sync_nick(self):
        self.on_nick_change(self.nick_box.text)

    def _toggle_kb(self):
        if VIRTUAL_KB.visible:
            VIRTUAL_KB.close()
        else:
            box = next((b for b in self.inputs if b.focused), self.nick_box)
            box.focused = True
            VIRTUAL_KB.open_for(box, on_change=(self._sync_nick if box is self.nick_box else None))

    def _click_general(self):
        if self.busy:
            return
        self._sync_nick()
        self.on_join_general()

    def _click_join_code(self):
        if self.busy:
            return
        self._sync_nick()
        self.on_join_code(self.join_code_box.text, self.join_pw_box.text)

    def _click_create(self):
        if self.busy:
            return
        self._sync_nick()
        self.on_create_room(self.new_name_box.text, self.new_seed_box.text, self.new_pw_box.text)

    def set_rooms(self, rooms, general_players=None, saved_rooms=None):
        live = [r for r in (rooms or []) if not r.get("is_general")]
        live_by_code = {str(r.get("code", "")).upper(): dict(r) for r in live if r.get("code")}
        merged = []
        seen_codes = set()
        for sr in (saved_rooms or []):
            code = str(sr.get("code", "")).upper()
            if not code or code in seen_codes:
                continue
            seen_codes.add(code)
            item = dict(live_by_code.get(code, sr))
            item["_saved"] = True
            item["_owned"] = bool(sr.get("owned", False))
            if sr.get("password"):
                item["_saved_pw"] = sr["password"]
            merged.append(item)
        for r in live:
            code = str(r.get("code", "")).upper()
            if code and code in seen_codes:
                continue
            seen_codes.add(code)
            merged.append(dict(r))
        self.rooms = merged[:6]
        if general_players is not None:
            self.general_players = list(general_players)
        self.room_buttons = []
        x, y = self.px + 30, self.py + 162
        for i, r in enumerate(self.rooms):
            ry = y + i * 54
            btn = W.Button("Entrar", (x + 365, ry + 8, 95, 34), lambda room=r: self._click_room(room))
            self.room_buttons.append((r, btn))

    def _click_room(self, room):
        if self.busy:
            return
        self._sync_nick()
        if room.get("is_private") and not room.get("_saved_pw"):
            self.join_code_box.text = room.get("code", "")
            self.join_pw_box.focused = True
            self.set_status(f"Sala '{room.get('name')}' requiere contraseña. Escríbela y pulsa Entrar.", S.C_GOLD)
            return
        self.on_join_room(room)

    def set_status(self, msg, color=S.C_DIM):
        self.status = msg
        self.status_color = color

    def update(self, dt):
        m = pygame.mouse.get_pos()
        for b in self.buttons:
            b.update(dt, m)
        for _r, b in self.room_buttons:
            b.update(dt, m)

    def event(self, e):
        if VIRTUAL_KB.handle_event(e):
            return True
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            VIRTUAL_KB.close()
            self.on_back()
            return True
        for box in self.inputs:
            if box.key_event(e):
                if box is self.nick_box:
                    self._sync_nick()
                return True
        pos = None
        is_touch = False
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
            is_touch = getattr(e, "touch", False)
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
            is_touch = True
        if pos:
            from . import touch_controls as TC
            open_kb = is_touch or TC.is_mobile_or_apk_platform()
            for box in self.inputs:
                box.click(pos, open_kb=open_kb, on_change=(self._sync_nick if box is self.nick_box else None))
            for b in self.buttons:
                if b.click(pos):
                    audio.play("click")
                    return True
            for _r, b in self.room_buttons:
                if b.click(pos):
                    audio.play("click")
                    return True
        return False

    def draw(self, surf):
        surf.blit(_dim(185, (4, 6, 14)), (0, 0))
        x, y, w, h = self.px, self.py, self.pw, self.ph
        W.panel(surf, (x, y, w, h), 240, 16)
        W.text(surf, "MODO MULTIJUGADOR", (x + 30, y + 18), 38, S.C_GOLD)
        W.text(surf, "Apodo:", (x + 30, y + 74), 24, S.C_TEXT)
        self.nick_box.draw(surf)

        # Columna izquierda: Salas disponibles
        W.text(surf, "Salas de jugadores", (x + 30, y + 126), 28, S.C_TEXT)
        if not self.room_buttons:
            W.panel(surf, (x + 30, y + 162, 470, 80), 190, 10, (70, 74, 100), (20, 22, 34), shadow=False)
            W.text(surf, "No hay salas personalizadas activas aún.", (x + 265, y + 190), 21, S.C_DIM, "center")
            W.text(surf, "Crea una o entra directo al Servidor General.", (x + 265, y + 216), 19, S.C_DIM, "center")
        else:
            for r, btn in self.room_buttons:
                ry = btn.rect.y - 8
                W.panel(surf, (x + 30, ry, 470, 50), 205, 9, (74, 78, 110), (22, 25, 38), shadow=False)
                lock = " [Privada]" if r.get("is_private") else ""
                tag = " [Tuya]" if r.get("_owned") else " [Guardada]" if r.get("_saved") else ""
                W.text(surf, f"{r.get('name', 'Sala')}{lock}{tag}", (x + 42, ry + 7), 21, S.C_GOLD if r.get("_saved") else S.C_TEXT)
                W.text(surf, f"Código: {r.get('code', '')}  ·  Semilla: {r.get('seed', '')}", (x + 42, ry + 29), 17, S.C_DIM)
                btn.draw(surf)

        # Columna derecha: Unirse por código y Crear sala
        W.text(surf, "Unirse por código", (x + 540, y + 126), 26, S.C_TEXT)
        self.join_code_box.draw(surf)
        self.join_pw_box.draw(surf)

        W.text(surf, "Crear nueva sala", (x + 540, y + 238), 26, S.C_TEXT)
        W.text(surf, "Nombre de sala", (x + 540, y + 280), 20, S.C_DIM)
        self.new_name_box.draw(surf)
        W.text(surf, "Semilla / Clave opcional", (x + 540, y + 342), 20, S.C_DIM)
        self.new_seed_box.draw(surf)
        self.new_pw_box.draw(surf)

        for b in self.buttons:
            b.draw(surf)

        # Panel de jugadores conectados en el Servidor General
        gp_names = [p.get("nickname", "Jugador") for p in self.general_players[:8]]
        gp_txt = (", ".join(gp_names) + (f" (+{len(self.general_players) - 8})" if len(self.general_players) > 8 else "")) if gp_names else "Ninguno conectado aún"
        W.text(surf, f"Servidor General ({len(self.general_players)} en línea): {gp_txt}", (x + 30, y + h - 54), 19, (150, 225, 255))
        VIRTUAL_KB.draw(surf)

        W.text(surf, self.status, (x + w // 2, y + h - 22), 22, self.status_color, "midbottom")


class AuthMenu:
    """Pantalla de inicio de sesión o registro con correo y contraseña para multijugador."""

    def __init__(self, email, nickname, on_back, on_login, on_signup):
        self.on_back = on_back
        self.on_login = on_login
        self.on_signup = on_signup
        self.px, self.py, self.pw, self.ph = (S.SCREEN_W - 560) // 2, 130, 560, 450
        x, y = self.px, self.py

        self.email_box = _InputBox((x + 40, y + 108, 480, 40), "Correo electrónico", email, 64)
        self.pw_box = _InputBox((x + 40, y + 184, 480, 40), "Contraseña (mín. 6 caracteres)", "", 48, masked=True)
        self.nick_box = _InputBox((x + 40, y + 260, 480, 40), "Apodo en el juego (para registro)", nickname, 18)
        self.inputs = [self.email_box, self.pw_box, self.nick_box]
        self.buttons = [
            W.Button("Iniciar sesión", (x + 40, y + 324, 230, 46), self._click_login),
            W.Button("Crear cuenta", (x + 290, y + 324, 230, 46), self._click_signup),
            W.Button("Volver", (x + 40, y + 382, 200, 36), on_back),
            W.Button("Teclado", (x + 320, y + 382, 200, 36), self._toggle_kb),
        ]
        self.status = "Inicia sesión o crea una cuenta para jugar en línea"
        self.status_color = S.C_DIM
        self.busy = False

    def _click_login(self):
        if not self.busy:
            self.on_login(self.email_box.text, self.pw_box.text)

    def _click_signup(self):
        if not self.busy:
            self.on_signup(self.email_box.text, self.pw_box.text, self.nick_box.text)

    def _toggle_kb(self):
        if VIRTUAL_KB.visible:
            VIRTUAL_KB.close()
        else:
            box = next((b for b in self.inputs if b.focused), self.email_box)
            box.focused = True
            VIRTUAL_KB.open_for(box)

    def set_status(self, msg, color=S.C_DIM):
        self.status = msg
        self.status_color = color

    def update(self, dt):
        m = pygame.mouse.get_pos()
        for b in self.buttons:
            b.update(dt, m)

    def event(self, e):
        if VIRTUAL_KB.handle_event(e):
            return True
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            VIRTUAL_KB.close()
            self.on_back()
            return True
        if e.type == pygame.KEYDOWN and e.key == pygame.K_RETURN and not self.busy:
            self._click_login()
            return True
        for box in self.inputs:
            if box.key_event(e):
                return True
        pos = None
        is_touch = False
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
            is_touch = getattr(e, "touch", False)
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
            is_touch = True
        if pos:
            from . import touch_controls as TC
            open_kb = is_touch or TC.is_mobile_or_apk_platform()
            for box in self.inputs:
                box.click(pos, open_kb=open_kb)
            for b in self.buttons:
                if b.click(pos):
                    audio.play("click")
                    return True
        return False

    def draw(self, surf):
        surf.blit(_dim(185, (4, 6, 14)), (0, 0))
        x, y, w, h = self.px, self.py, self.pw, self.ph
        W.panel(surf, (x, y, w, h), 242, 16)
        W.text(surf, "CUENTA MULTIJUGADOR", (x + w // 2, y + 22), 34, S.C_GOLD, "midtop")
        W.text(surf, "Correo electrónico", (x + 40, y + 82), 20, S.C_DIM)
        self.email_box.draw(surf)
        W.text(surf, "Contraseña", (x + 40, y + 158), 20, S.C_DIM)
        self.pw_box.draw(surf)
        W.text(surf, "Apodo (al crear cuenta)", (x + 40, y + 234), 20, S.C_DIM)
        self.nick_box.draw(surf)
        for b in self.buttons:
            b.draw(surf)
        W.text(surf, self.status, (x + w // 2, y + h - 14), 19, self.status_color, "midbottom")
        VIRTUAL_KB.draw(surf)


class ChatOverlay:
    """Chat en tiempo real dentro de salas multijugador (PC y Android)."""

    def __init__(self):
        self.open = False
        self.text = ""
        self._is_apk = False
        self._close_rect = pygame.Rect(482, 78, 84, 28)
        self._send_rect = pygame.Rect(392, 78, 84, 28)

    def _sync_rects(self, msgs_count, is_apk):
        x = 220 if is_apk else 18
        w_box = 350 if is_apk else 420
        base_y = 44 if is_apk else (S.SCREEN_H - 130)
        iy = (base_y + max(28, msgs_count * 20 + 10) + 6) if is_apk else (base_y + 4)
        self._send_rect = pygame.Rect(x + w_box - 178, iy + 2, 84, 28)
        self._close_rect = pygame.Rect(x + w_box - 88, iy + 2, 84, 28)
        return x, w_box, base_y, iy

    def toggle_or_prompt(self, mp_session):
        self.open = not self.open
        if not self.open:
            self.text = ""

    def handle_event(self, e, mp_session):
        if not self.open:
            return False
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if pos:
            if self._close_rect.inflate(16, 16).collidepoint(pos):
                self.open = False
                self.text = ""
                return True
            if self._send_rect.inflate(16, 16).collidepoint(pos):
                if mp_session and self.text.strip():
                    mp_session.send_chat(self.text.strip())
                self.open = False
                self.text = ""
                return True
        if e.type != pygame.KEYDOWN:
            return False
        if e.key == pygame.K_ESCAPE:
            self.open = False
            self.text = ""
            return True
        if e.key == pygame.K_RETURN:
            if self.text.strip():
                mp_session.send_chat(self.text.strip())
            self.open = False
            self.text = ""
            return True
        if e.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
            return True
        ch = getattr(e, "unicode", "")
        if ch and ch.isprintable() and len(self.text) < 120:
            self.text += ch
        return True

    def draw(self, surf, messages, is_apk=False):
        self._is_apk = bool(is_apk)
        msgs = (messages or [])[-(3 if is_apk else 6):]
        x, w_box, base_y, iy = self._sync_rects(len(msgs), is_apk)
        if msgs or self.open:
            h = max(28, len(msgs) * 20 + 10)
            y = base_y if is_apk else (base_y - h)
            W.panel(surf, (x, y, w_box, h), 105 if is_apk else 145, 8, (70, 78, 108), (12, 14, 24), shadow=False)
            for i, m in enumerate(msgs):
                nick = m.get("nickname", "Jugador")
                txt = m.get("message", "")
                W.text(surf, f"{nick}: {txt}"[:(44 if is_apk else 56)], (x + 8, y + 5 + i * 20), 16 if is_apk else 18, S.C_TEXT)
        if self.open:
            W.panel(surf, (x, iy, w_box, 32), 220, 8, S.C_GOLD, (18, 22, 34), shadow=False)
            shown = self.text + "|"
            W.text(surf, f"Chat: {shown}"[:26], (x + 10, iy + 7), 19, S.C_GOLD)
            W.Button("Enviar", self._send_rect, lambda: None).draw(surf)
            W.Button("Cerrar", self._close_rect, lambda: None).draw(surf)
        elif not is_apk:
            W.text(surf, "[T] Chat", (x + 4, base_y + 8), 16, S.C_DIM)


class NPCDialogOverlay:
    """Diálogo interactivo con NPCs: cadena de misiones y tienda por Gemas."""

    def __init__(self):
        self.npc = None

    @property
    def open(self):
        return self.npc is not None

    def show(self, npc):
        self.npc = npc

    def close(self):
        self.npc = None

    def handle_event(self, e, game):
        if not self.open:
            return False
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_e):
            self.close()
            return True
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if pos:
            w, h = 600, 440
            x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
            act_rect = pygame.Rect(x + 24, y + 188, 220, 38)
            cls_rect = pygame.Rect(x + w - 120, y + 14, 96, 32).inflate(20, 20)
            if cls_rect.collidepoint(pos):
                self.close()
                audio.play("click")
                return True
            if act_rect.collidepoint(pos):
                self._do_action(game)
                audio.play("click")
                return True
            # Botones de compra en tienda del NPC
            for i, (item_id, qty, cost) in enumerate(getattr(self.npc, "shop", [])):
                bx = x + 24 + i * 186
                by = y + 365
                if pygame.Rect(bx, by, 174, 36).collidepoint(pos):
                    self._buy_item(game, item_id, qty, cost)
                    audio.play("click")
                    return True
        return False

    def _buy_item(self, game, item_id, qty, cost):
        from .. import items as item_mod
        inv = game.player.inv
        if inv.count("gem") < cost:
            game.notify(f"Necesitas {cost} Gemas", S.C_BAD)
            return
        inv.remove("gem", cost)
        inv.add(item_id, qty)
        name = item_mod.ITEMS[item_id].name
        game.notify(f"Compraste {qty}x {name} (-{cost} Gemas)", S.C_GOOD)

    def _do_action(self, game):
        if not self.npc:
            return
        qid = self.npc.current_quest(game.quests)
        qm = game.quests
        if qm.is_ready(qid):
            if qm.claim(qid, game.player):
                game.notify("¡Misión completada! +Gemas +XP +Objetos", S.C_GOOD)
                audio.play("levelup", 0.7)
                if game.mp_session:
                    from ..world.quests import QUESTS
                    game.mp_session.push_quest(qid, QUESTS[qid]["goal"], "completed")
        elif qid not in qm.active and qid not in qm.completed:
            if qm.accept(qid):
                game.notify("Misión aceptada", S.C_GOLD)
                if game.mp_session:
                    game.mp_session.push_quest(qid, 0, "active")

    def draw(self, surf, game):
        if not self.open:
            return
        from .. import items as item_mod
        from ..world.quests import QUESTS
        npc = self.npc
        qid = npc.current_quest(game.quests)
        q = QUESTS[qid]
        qm = game.quests
        w, h = 600, 440
        x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
        W.panel(surf, (x, y, w, h), 242, 16)
        W.text(surf, f"{npc.name}  ·  {npc.role}", (x + 24, y + 18), 25, S.C_GOLD)
        W.Button("Cerrar", (x + w - 120, y + 14, 96, 32), lambda: None).draw(surf)
        W.text(surf, npc.greeting, (x + 24, y + 52), 18, S.C_TEXT)

        W.panel(surf, (x + 24, y + 82, w - 48, 100), 205, 10, (70, 76, 110), (22, 25, 38), shadow=False)
        W.text(surf, f"Misión: {q['title']}", (x + 36, y + 90), 20, S.C_GOLD)
        W.text(surf, q["desc"], (x + 36, y + 114), 17, S.C_TEXT)
        prog = qm.active.get(qid, 0)
        if qid in qm.completed:
            W.text(surf, "Todas las misiones de este NPC completadas", (x + 36, y + 144), 17, S.C_GOOD)
            btn_label = "Completada"
        elif qm.is_ready(qid):
            W.text(surf, f"Progreso: {prog}/{q['goal']} ¡Lista para reclamar!", (x + 36, y + 144), 17, S.C_GOOD)
            btn_label = "Reclamar recompensa"
        elif qid in qm.active:
            W.text(surf, f"Progreso: {prog}/{q['goal']}  ·  +{q['gems']} Gemas, +{q['xp']} XP", (x + 36, y + 144), 17, (170, 225, 255))
            btn_label = "En progreso"
        else:
            W.text(surf, f"Recompensa: {q['gems']} Gemas, {q['xp']} XP + objetos", (x + 36, y + 144), 17, S.C_DIM)
            btn_label = "Aceptar misión"

        W.Button(btn_label, (x + 24, y + 188, 220, 38), lambda: None).draw(surf)
        W.text(surf, f"Tus Gemas: {game.player.inv.count('gem')}", (x + w - 24, y + 198), 18, (110, 238, 255), "topright")

        # Sección Tienda
        W.text(surf, "Tienda del asentamiento (compra con Gemas)", (x + 24, y + 244), 20, S.C_GOLD)
        for i, (item_id, qty, cost) in enumerate(getattr(npc, "shop", [])):
            bx = x + 24 + i * 186
            by = y + 276
            W.panel(surf, (bx, by, 174, 82), 205, 8, (70, 76, 110), (20, 24, 36), shadow=False)
            surf.blit(item_mod.icon(item_id, 32), (bx + 10, by + 12))
            name = item_mod.ITEMS[item_id].name
            W.text(surf, f"{qty}x {name}"[:17], (bx + 50, by + 12), 15, S.C_TEXT)
            W.text(surf, f"Precio: {cost} Gemas", (bx + 50, by + 34), 14, (110, 238, 255))
            W.Button(f"Comprar ({cost})", (bx, by + 89, 174, 36), lambda: None).draw(surf)


class QuestPartyOverlay:
    """Panel unificado de Misiones (para todos) y Grupos multijugador (tecla J)."""

    def __init__(self):
        self.open = False
        self.code_box = _InputBox((S.SCREEN_W // 2 + 40, 250, 200, 36), "Código grupo", "", 8)
        self.name_box = _InputBox((S.SCREEN_W // 2 + 40, 340, 200, 36), "Nombre grupo", "", 20)
        self.status = ""

    def toggle(self):
        self.open = not self.open
        self.status = ""

    def handle_event(self, e, game):
        if not self.open:
            return False
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_j):
            self.open = False
            return True
        if self.code_box.key_event(e) or self.name_box.key_event(e):
            return True
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if pos:
            self.code_box.click(pos)
            self.name_box.click(pos)
            cx = S.SCREEN_W // 2
            # Botón cerrar
            if pygame.Rect(cx + 310, 110, 90, 34).inflate(20, 20).collidepoint(pos):
                self.open = False
                audio.play("click")
                return True
            if game.mp_session:
                if pygame.Rect(cx + 250, 250, 140, 36).collidepoint(pos):
                    code = self.code_box.text.strip().upper()
                    if code:
                        game.net_client.submit(
                            game.net_client.join_party_by_code,
                            game.mp_session.room_id, code, game.profile["player_id"], game.profile["nickname"]
                        )
                        self.status = f"Uniéndose a {code}..."
                    return True
                if pygame.Rect(cx + 250, 340, 140, 36).collidepoint(pos):
                    name = self.name_box.text.strip() or f"Grupo de {game.profile['nickname']}"
                    game.net_client.submit(
                        game.net_client.create_party,
                        game.mp_session.room_id, name, game.profile["player_id"], game.profile["nickname"]
                    )
                    self.status = "Creando grupo..."
                    return True
                if game.mp_session.my_party and pygame.Rect(cx + 40, 460, 200, 38).collidepoint(pos):
                    game.net_client.submit(game.net_client.leave_party, game.mp_session.room_id, game.profile["player_id"])
                    game.mp_session.my_party = None
                    self.status = "Saliste del grupo."
                    return True
        return False

    def draw(self, surf, game):
        if not self.open:
            return
        from ..world.quests import QUESTS
        surf.blit(_dim(170, (4, 6, 14)), (0, 0))
        w, h = 860, 480
        x, y = (S.SCREEN_W - w) // 2, 100
        W.panel(surf, (x, y, w, h), 242, 16)
        W.text(surf, "MISIONES Y GRUPO", (x + 28, y + 18), 32, S.C_GOLD)
        W.Button("Cerrar", (S.SCREEN_W // 2 + 310, 110, 90, 34), lambda: None).draw(surf)

        # Columna izquierda: todas las misiones disponibles
        W.text(surf, "Misiones del mundo", (x + 28, y + 66), 24, S.C_TEXT)
        qm = game.quests
        for i, q in enumerate(QUESTS.values()):
            qy = y + 102 + i * 70
            W.panel(surf, (x + 28, qy, 400, 62), 200, 8, (70, 76, 110), (22, 25, 38), shadow=False)
            if q["id"] in qm.completed:
                st_txt, col = "Completada", S.C_GOOD
            elif qm.is_ready(q["id"]):
                st_txt, col = f"{q['goal']}/{q['goal']} ¡Lista! ({q['npc']})", S.C_GOOD
            elif q["id"] in qm.active:
                st_txt, col = f"Progreso: {qm.active[q['id']]}/{q['goal']}", (160, 225, 255)
            else:
                st_txt, col = f"Disponible ({q['npc']})", S.C_GOLD
            W.text(surf, q["title"], (x + 40, qy + 8), 20, S.C_TEXT)
            W.text(surf, st_txt, (x + 40, qy + 34), 17, col)

        # Columna derecha: Grupos y jugadores en línea
        rx = S.SCREEN_W // 2 + 40
        W.text(surf, "Grupo (Multijugador)", (rx, y + 66), 24, S.C_TEXT)
        if not game.mp_session:
            W.text(surf, "Disponible en modo Multijugador.", (rx, y + 110), 20, S.C_DIM)
            return

        mp = game.mp_session
        if mp.my_party:
            W.text(surf, f"Grupo: {mp.my_party['name']} [Código: {mp.my_party['code']}]", (rx, y + 104), 20, S.C_GOOD)
            mems = [m["nickname"] for m in mp.party_members if m.get("party_id") == mp.my_party["id"]]
            W.text(surf, f"Miembros: {', '.join(mems)}", (rx, y + 128), 18, S.C_TEXT)
            W.Button("Salir del grupo", (rx, 460, 200, 38), lambda: None).draw(surf)
        else:
            W.text(surf, "Sin grupo (misiones compartidas con la sala).", (rx, y + 104), 18, S.C_DIM)

        self.code_box.draw(surf)
        W.Button("Unirse", (rx + 210, 250, 140, 36), lambda: None).draw(surf)
        self.name_box.draw(surf)
        W.Button("Crear grupo", (rx + 210, 340, 140, 36), lambda: None).draw(surf)

        online = [game.profile["nickname"]] + [rp.nickname for rp in mp.remote_players.values()]
        W.text(surf, f"En esta sala ({len(online)}): {', '.join(online[:6])}", (rx, 412), 18, (165, 225, 255))
        if self.status:
            W.text(surf, self.status, (rx, 515), 18, S.C_GOLD)


def draw_active_quests_hud(surf, quests, is_apk=False, key_hint="J"):
    """Muestra las misiones activas aceptadas y su progreso en el HUD."""
    if not quests or not quests.active:
        return
    from ..world.quests import QUESTS
    items_list = list(quests.active.items())[:4]
    w = 248 if not is_apk else 206
    h = 28 + len(items_list) * 38
    x = S.SCREEN_W - w - 14
    y = 248 if not is_apk else 244
    W.panel(surf, (x, y, w, h), 145, 10, (82, 92, 128), (14, 16, 26), shadow=False)
    W.text(surf, f"Misiones activas [{key_hint}]", (x + 10, y + 6), 17, S.C_GOLD)
    for i, (qid, prog) in enumerate(items_list):
        q = QUESTS.get(qid)
        if not q:
            continue
        qy = y + 28 + i * 38
        ready = prog >= q["goal"]
        col = S.C_GOOD if ready else S.C_TEXT
        W.text(surf, f"{q['title'][:22]}", (x + 10, qy), 15, col)
        W.text(surf, f"{prog}/{q['goal']}" + (" !" if ready else ""), (x + w - 10, qy), 15, S.C_GOOD if ready else S.C_DIM, "topright")
        W.bar(surf, x + 10, qy + 20, w - 20, 6, prog / max(1, q["goal"]), S.C_GOOD if ready else S.C_GOLD)


class WorldMapOverlay:
    """Mapa desplegable con tecla M: biomas, aldeas, castillos, ciudades, cuevas y estructuras."""

    def __init__(self):
        self.open = False
        self._terrain_surf = None
        self._last_center = None

    def toggle(self):
        self.open = not self.open
        if self.open:
            self._last_center = None

    def handle_event(self, e):
        if not self.open:
            return False
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_m, pygame.K_ESCAPE):
            self.open = False
            return True
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if pos:
            w, h = 760, 560
            x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
            if pygame.Rect(x + w - 100, y + 14, 84, 32).inflate(20, 20).collidepoint(pos):
                self.open = False
                audio.play("click")
                return True
        return False

    def draw(self, surf, game):
        if not self.open or not game.player:
            return
        from ..world import terrain as T
        surf.blit(_dim(185, (4, 6, 14)), (0, 0))
        w, h = 760, 560
        x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
        W.panel(surf, (x, y, w, h), 244, 16)
        W.text(surf, "MAPA DEL MUNDO [M]", (x + 24, y + 16), 30, S.C_GOLD)
        W.Button("Cerrar", (x + w - 100, y + 14, 84, 32), lambda: None).draw(surf)

        mw, mh = 712, 430
        mx, my = x + 24, y + 60
        px_tile = int(game.player.x // S.TILE)
        py_tile = int(game.player.y // S.TILE)
        span = 54  # +-54 casillas alrededor del jugador

        if self._terrain_surf is None or self._last_center != (px_tile // 4, py_tile // 4, game.level.is_cave):
            self._last_center = (px_tile // 4, py_tile // 4, game.level.is_cave)
            grid = pygame.Surface((span * 2, span * 2))
            colors = T.MINIMAP_COLORS
            for dy in range(-span, span):
                for dx in range(-span, span):
                    t = game.level.tile(px_tile + dx, py_tile + dy)
                    grid.set_at((dx + span, dy + span), colors.get(t, (40, 44, 56)))
            self._terrain_surf = pygame.transform.scale(grid, (mw, mh))

        surf.blit(self._terrain_surf, (mx, my))
        pygame.draw.rect(surf, S.C_PANEL_EDGE, (mx, my, mw, mh), 2)

        def to_map(tx, ty):
            rx = (tx - px_tile + span) / (span * 2)
            ry = (ty - py_tile + span) / (span * 2)
            return int(mx + rx * mw), int(my + ry * mh)

        # Estructuras construidas
        for (stx, sty), st in game.level.structs.items():
            if abs(stx - px_tile) < span and abs(sty - py_tile) < span:
                sx, sy = to_map(stx, sty)
                col = (245, 210, 90) if st.kind in ("bed", "chest", "crafting_table", "oven") else (180, 185, 200)
                pygame.draw.rect(surf, col, (sx - 2, sy - 2, 5, 5))

        # Cuevas cercanas
        for ch in game.level.chunks.values():
            for o in ch.objects:
                if o.kind == "cavedoor":
                    otx, oty = int(o.x // S.TILE), int(o.y // S.TILE)
                    if abs(otx - px_tile) < span and abs(oty - py_tile) < span:
                        sx, sy = to_map(otx, oty)
                        pygame.draw.circle(surf, (185, 110, 255), (sx, sy), 5)

        # Aldeas, Castillos y Ciudades + NPCs (solo superficie)
        if not game.level.is_cave:
            for st in getattr(game, "settlements", []):
                sx, sy = to_map(st["tx"], st["ty"])
                sx = max(mx + 14, min(mx + mw - 14, sx))
                sy = max(my + 14, min(my + mh - 14, sy))
                pygame.draw.rect(surf, S.C_GOLD, (sx - 6, sy - 6, 12, 12), border_radius=3)
                W.text(surf, f"{st['kind']}: {st['name']}", (sx, sy - 10), 15, S.C_GOLD, "midbottom")
            for npc in getattr(game, "npcs", []):
                ntx, nty = int(npc.x // S.TILE), int(npc.y // S.TILE)
                if abs(ntx - px_tile) < span and abs(nty - py_tile) < span:
                    sx, sy = to_map(ntx, nty)
                    pygame.draw.circle(surf, (110, 245, 145), (sx, sy), 4)

        # Jugadores remotos y jugador local
        if game.mp_session:
            for rp in game.mp_session.active_remotes(game.level):
                rtx, rty = int(rp.x // S.TILE), int(rp.y // S.TILE)
                if abs(rtx - px_tile) < span and abs(rty - py_tile) < span:
                    sx, sy = to_map(rtx, rty)
                    pygame.draw.circle(surf, (110, 210, 255), (sx, sy), 5)
                    W.text(surf, rp.nickname, (sx, sy - 8), 14, (170, 230, 255), "midbottom")

        cx_m, cy_m = to_map(px_tile, py_tile)
        pygame.draw.circle(surf, (255, 255, 255), (cx_m, cy_m), 6)
        pygame.draw.circle(surf, (235, 70, 70), (cx_m, cy_m), 4)

        W.text(
            surf,
            "Rojo/Blanco: Tú  ·  Dorado: Aldeas/Castillos/Ciudades  ·  Verde: NPCs  ·  Morado: Cuevas",
            (x + w // 2, y + h - 22),
            16,
            S.C_DIM,
            "midbottom",
        )


class OptionsControlsOverlay:
    """Menú de opciones, coordenadas y reasignación de teclado / mando (PC, Web, Móvil y APK)."""

    def __init__(self, keybinds, on_save_cb, on_close_cb, gamepad_binds=None, on_save_gp_cb=None,
                 prefs=None, on_save_prefs_cb=None, get_touch_cb=None, toggle_touch_cb=None,
                 get_fs_cb=None, toggle_fs_cb=None):
        self.keybinds = keybinds
        self.on_save_cb = on_save_cb
        self.on_close_cb = on_close_cb
        self.gamepad_binds = gamepad_binds if gamepad_binds is not None else {}
        self.on_save_gp_cb = on_save_gp_cb
        self.prefs = prefs if prefs is not None else {"show_coords": False}
        self.on_save_prefs_cb = on_save_prefs_cb
        self.get_touch_cb = get_touch_cb
        self.toggle_touch_cb = toggle_touch_cb
        self.get_fs_cb = get_fs_cb
        self.toggle_fs_cb = toggle_fs_cb
        self.tab = "keyboard"  # "keyboard" | "gamepad"
        self.listening_action = None
        self.gamepad_name = ""

    def poll_gamepad(self, gp):
        self.gamepad_name = getattr(gp, "connected_name", "")
        if self.tab == "keyboard" and self.listening_action and ("dash" in gp.just_pressed or "pause" in gp.just_pressed):
            self.listening_action = None
            audio.play("click")
            return
        if self.tab == "gamepad" and self.listening_action and gp.raw_just_pressed:
            btn = int(gp.raw_just_pressed[0])
            self.gamepad_binds[self.listening_action] = btn
            if self.on_save_gp_cb:
                self.on_save_gp_cb(self.gamepad_binds)
            self.listening_action = None
            audio.play("click")

    def handle_event(self, e):
        from . import keybinds as KB
        if self.listening_action:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    self.listening_action = None
                    audio.play("click")
                    return True
                if self.tab == "keyboard":
                    self.keybinds[self.listening_action] = e.key
                    self.on_save_cb(self.keybinds)
                    self.listening_action = None
                    audio.play("click")
                    return True
            if (e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1) or (
                hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN
            ):
                self.listening_action = None
                audio.play("click")
                return True
            return True

        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.on_close_cb()
            return True

        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if pos:
            w, h = 880, 590
            x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
            if pygame.Rect(x + w - 134, y + 12, 112, 44).collidepoint(pos):
                self.on_close_cb()
                audio.play("click")
                return True
            # Pestañas Teclado / Mando
            if pygame.Rect(x + 28, y + 62, 134, 44).collidepoint(pos):
                self.tab = "keyboard"
                self.listening_action = None
                audio.play("click")
                return True
            if pygame.Rect(x + 172, y + 62, 146, 44).collidepoint(pos):
                self.tab = "gamepad"
                self.listening_action = None
                audio.play("click")
                return True
            # Toggle Coordenadas
            if pygame.Rect(x + 332, y + 62, 174, 44).collidepoint(pos):
                self.prefs["show_coords"] = not self.prefs.get("show_coords", False)
                if self.on_save_prefs_cb:
                    self.on_save_prefs_cb(self.prefs)
                audio.play("click")
                return True
            # Toggle Táctil
            if self.toggle_touch_cb and pygame.Rect(x + 518, y + 62, 156, 44).collidepoint(pos):
                self.toggle_touch_cb()
                audio.play("click")
                return True
            # Toggle Pantalla Completa (Navegador / Escritorio)
            if self.toggle_fs_cb and pygame.Rect(x + 686, y + 62, 166, 44).collidepoint(pos):
                self.toggle_fs_cb()
                audio.play("click")
                return True
            # Restablecer
            if pygame.Rect(x + 28, y + h - 56, 188, 44).collidepoint(pos):
                if self.tab == "keyboard":
                    self.keybinds.clear()
                    self.keybinds.update(KB.DEFAULT_KEYBINDS)
                    self.on_save_cb(self.keybinds)
                else:
                    self.gamepad_binds.clear()
                    self.gamepad_binds.update(KB.DEFAULT_GAMEPAD_BINDS)
                    if self.on_save_gp_cb:
                        self.on_save_gp_cb(self.gamepad_binds)
                audio.play("click")
                return True
            items_list = KB.KEYBIND_ORDER if self.tab == "keyboard" else KB.GAMEPAD_ORDER
            for i, (act, _lbl) in enumerate(items_list):
                col = i // 8
                row = i % 8
                bx = x + 28 + col * 420
                by = y + 118 + row * 48
                if pygame.Rect(bx + 232, by, 168, 44).collidepoint(pos):
                    self.listening_action = act
                    audio.play("click")
                    return True
        return False

    def draw(self, surf):
        from . import keybinds as KB
        surf.blit(_dim(195, (4, 6, 14)), (0, 0))
        w, h = 880, 590
        x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
        m = pygame.mouse.get_pos()
        W.panel(surf, (x, y, w, h), 244, 16)
        W.text(surf, "OPCIONES Y CONTROLES", (x + 28, y + 18), 30, S.C_GOLD)

        close_btn = W.Button("Cerrar", (x + w - 134, y + 12, 112, 44), lambda: None)
        close_btn.hover = close_btn.rect.collidepoint(m)
        close_btn.draw(surf)

        # Pestañas y opciones rápidas
        for rx, rw, lbl, active in [
            (x + 28, 134, "Teclado", self.tab == "keyboard"),
            (x + 172, 146, "Mando / Control", self.tab == "gamepad"),
        ]:
            hov = pygame.Rect(rx, y + 62, rw, 44).collidepoint(m)
            edge = S.C_GOLD if active else ((140, 150, 185) if hov else S.C_PANEL_EDGE)
            fill = (52, 56, 82) if active else ((32, 37, 54) if hov else (24, 28, 42))
            W.panel(surf, (rx, y + 62, rw, 44), 235, 8, edge, fill, shadow=False)
            W.text(surf, lbl, (rx + rw // 2, y + 84), 17, S.C_GOLD if active else S.C_TEXT, "center")

        c_on = self.prefs.get("show_coords", False)
        c_hov = pygame.Rect(x + 332, y + 62, 174, 44).collidepoint(m)
        W.panel(surf, (x + 332, y + 62, 174, 44), 235, 8, S.C_GOOD if c_on else ((140, 150, 185) if c_hov else S.C_PANEL_EDGE),
                (30, 58, 44) if c_on else ((32, 37, 54) if c_hov else (24, 28, 42)), shadow=False)
        W.text(surf, f"Coords: {'SÍ' if c_on else 'NO'}", (x + 419, y + 84), 16, S.C_GOOD if c_on else S.C_TEXT, "center")

        if self.get_touch_cb:
            t_on = self.get_touch_cb()
            t_hov = pygame.Rect(x + 518, y + 62, 156, 44).collidepoint(m)
            W.panel(surf, (x + 518, y + 62, 156, 44), 235, 8, S.C_GOOD if t_on else ((140, 150, 185) if t_hov else S.C_PANEL_EDGE),
                    (30, 58, 44) if t_on else ((32, 37, 54) if t_hov else (24, 28, 42)), shadow=False)
            W.text(surf, f"Táctil: {'SÍ' if t_on else 'NO'}", (x + 596, y + 84), 16, S.C_GOOD if t_on else S.C_TEXT, "center")

        if self.get_fs_cb:
            fs_on = self.get_fs_cb()
            fs_hov = pygame.Rect(x + 686, y + 62, 166, 44).collidepoint(m)
            W.panel(surf, (x + 686, y + 62, 166, 44), 235, 8, S.C_GOOD if fs_on else ((140, 150, 185) if fs_hov else S.C_PANEL_EDGE),
                    (30, 58, 44) if fs_on else ((32, 37, 54) if fs_hov else (24, 28, 42)), shadow=False)
            W.text(surf, f"Pant. Comp: {'SÍ' if fs_on else 'NO'}", (x + 769, y + 84), 15, S.C_GOOD if fs_on else S.C_TEXT, "center")

        items_list = KB.KEYBIND_ORDER if self.tab == "keyboard" else KB.GAMEPAD_ORDER
        for i, (act, lbl) in enumerate(items_list):
            col = i // 8
            row = i % 8
            bx = x + 28 + col * 420
            by = y + 118 + row * 48
            W.text(surf, lbl, (bx, by + 12), 19, S.C_TEXT)
            is_wait = self.listening_action == act
            r_btn = pygame.Rect(bx + 232, by, 168, 44)
            b_hov = r_btn.collidepoint(m)
            if self.tab == "keyboard":
                key_txt = "Pulsa tecla..." if is_wait else KB.key_label(self.keybinds.get(act, 0))
            else:
                key_txt = "Pulsa botón..." if is_wait else KB.gamepad_btn_label(self.gamepad_binds.get(act, 0))
            edge = S.C_GOLD if is_wait else ((140, 150, 185) if b_hov else S.C_PANEL_EDGE)
            fill = (52, 46, 26) if is_wait else ((36, 42, 62) if b_hov else (28, 32, 48))
            W.panel(surf, r_btn, 230, 8, edge, fill, shadow=False)
            W.text(surf, key_txt, (bx + 316, by + 22), 17, S.C_GOLD if is_wait else S.C_TEXT, "center")

        reset_btn = W.Button("Restablecer", (x + 28, y + h - 56, 188, 44), lambda: None)
        reset_btn.hover = reset_btn.rect.collidepoint(m)
        reset_btn.draw(surf)
        if self.listening_action:
            if self.tab == "keyboard":
                hint = "Pulsa una tecla para asignar  ·  Clic/Tocar o [Esc] para cancelar"
            else:
                hint = "Pulsa un botón del mando para asignar  ·  Clic/Tocar o [Esc] para cancelar"
            W.text(surf, hint, (x + w - 28, y + h - 34), 17, S.C_GOLD, "midright")
        elif self.tab == "gamepad":
            gp_msg = f"Mando: {self.gamepad_name}" if self.gamepad_name else "Conecta un mando (USB/Bluetooth) y pulsa un botón"
            W.text(surf, gp_msg, (x + w - 28, y + h - 34), 17, S.C_GOOD if self.gamepad_name else S.C_DIM, "midright")
        else:
            W.text(surf, "Haz clic en una tecla para cambiarla  ·  [Esc] Cerrar", (x + w - 28, y + h - 34), 17, S.C_DIM, "midright")


def draw_lore(surf):
    """Muestra la historia y crónicas del mundo de Faith of Surviving."""
    from ..world.lore import LORE_CHAPTERS
    surf.blit(_dim(200, (4, 6, 14)), (0, 0))
    w, h = 820, 520
    x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
    W.panel(surf, (x, y, w, h), 244, 16)
    W.text(surf, "CRÓNICAS DE FAITH OF SURVIVING", (S.SCREEN_W // 2, y + 20), 32, S.C_GOLD, "midtop")
    cy = y + 74
    for title, lines in LORE_CHAPTERS:
        W.text(surf, title, (x + 32, cy), 23, S.C_GOLD)
        cy += 30
        for ln in lines:
            W.text(surf, ln, (x + 42, cy), 18, S.C_TEXT)
            cy += 24
        cy += 18
    W.text(surf, "Pulsa cualquier tecla o haz clic para volver", (S.SCREEN_W // 2, y + h - 18), 19, S.C_DIM, "midbottom")


class TradeOverlay:
    """Interfaz de intercambio (tradeo) directo entre jugadores en multijugador (tecla X)."""

    def __init__(self):
        self.open = False
        self.target_idx = 0
        self.offer_count = 1
        self.req_item = "gem"
        self.req_count = 5

    def toggle(self):
        self.open = not self.open

    def handle_event(self, e, game):
        if not self.open:
            return False
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, game.keybinds.get("trade", pygame.K_x)):
            self.open = False
            return True
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = finger_pos(e)
        if not pos:
            return False

        w, h = 760, 440
        x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
        if pygame.Rect(x + w - 108, y + 14, 90, 32).inflate(20, 20).collidepoint(pos):
            self.open = False
            audio.play("click")
            return True
        if not game.mp_session:
            return True

        remotes = list(game.mp_session.remote_players.values())
        if remotes and pygame.Rect(x + 28, y + 84, 320, 38).collidepoint(pos):
            self.target_idx = (self.target_idx + 1) % len(remotes)
            return True
        if pygame.Rect(x + 28, y + 178, 320, 38).collidepoint(pos):
            opts = ["gem", "wood", "stone", "iron-ingot", "gold-ingot", "health-potion", "bread"]
            self.req_item = opts[(opts.index(self.req_item) + 1) % len(opts)] if self.req_item in opts else "gem"
            return True
        if pygame.Rect(x + 28, y + 230, 150, 38).collidepoint(pos):
            self.req_count = 1 if self.req_count >= 20 else self.req_count + 1
            return True
        if remotes and pygame.Rect(x + 28, y + 286, 320, 42).collidepoint(pos):
            held = game.player.inv.held()
            if not held:
                game.notify("Sostén en tu mano el objeto que quieres ofrecer", S.C_BAD)
                return True
            target = remotes[self.target_idx % len(remotes)]
            game.player.inv.remove(held.id, 1)
            game.net_client.submit(
                game.net_client.create_trade,
                game.mp_session.room_id,
                game.profile["player_id"],
                game.profile["nickname"],
                target.player_id,
                held.id,
                1,
                self.req_item,
                self.req_count,
            )
            game.notify(f"Oferta enviada a {target.nickname}", S.C_GOOD)
            return True

        # Aceptar o rechazar ofertas entrantes
        incoming = [
            tr for tr in game.mp_session.trades
            if tr.get("to_player_id") == game.profile["player_id"] and tr.get("status") == "pending"
        ][:4]
        rx = x + 380
        for i, tr in enumerate(incoming):
            iy = y + 90 + i * 78
            if pygame.Rect(rx, iy + 36, 150, 30).collidepoint(pos):
                if game.player.inv.count(tr["request_item"]) < int(tr["request_count"]):
                    game.notify("No tienes suficientes objetos para aceptar", S.C_BAD)
                    return True
                game.player.inv.remove(tr["request_item"], int(tr["request_count"]))
                game.player.inv.add(tr["offer_item"], int(tr["offer_count"]))
                game.net_client.submit(game.net_client.update_trade_status, tr["id"], "accepted")
                game.notify("¡Intercambio aceptado!", S.C_GOOD)
                return True
            if pygame.Rect(rx + 160, iy + 36, 150, 30).collidepoint(pos):
                game.net_client.submit(game.net_client.update_trade_status, tr["id"], "rejected")
                game.notify("Oferta rechazada", S.C_DIM)
                return True
        return True

    def draw(self, surf, game):
        if not self.open:
            return
        from .. import items as item_mod
        surf.blit(_dim(180, (4, 6, 14)), (0, 0))
        w, h = 760, 440
        x, y = (S.SCREEN_W - w) // 2, (S.SCREEN_H - h) // 2
        W.panel(surf, (x, y, w, h), 244, 16)
        W.text(surf, "INTERCAMBIO ENTRE JUGADORES [X]", (x + 28, y + 16), 28, S.C_GOLD)
        W.Button("Cerrar", (x + w - 108, y + 14, 90, 32), lambda: None).draw(surf)

        if not game.mp_session:
            W.text(surf, "Disponible únicamente en modo Multijugador.", (x + w // 2, y + h // 2), 22, S.C_DIM, "center")
            return

        remotes = list(game.mp_session.remote_players.values())
        tname = remotes[self.target_idx % len(remotes)].nickname if remotes else "Sin jugadores cerca"
        W.Button(f"Para: {tname} (clic cambiar)", (x + 28, y + 84, 320, 38), lambda: None).draw(surf)

        held = game.player.inv.held()
        hname = item_mod.ITEMS[held.id].name if held else "Ninguno (selecciona en barra)"
        W.text(surf, f"Ofreces (en mano): 1x {hname}", (x + 28, y + 140), 17, S.C_TEXT)
        rname = item_mod.ITEMS[self.req_item].name if self.req_item in item_mod.ITEMS else self.req_item
        W.Button(f"Pides: {rname} (clic cambiar)", (x + 28, y + 178, 320, 38), lambda: None).draw(surf)
        W.Button(f"Cantidad: {self.req_count} (+1)", (x + 28, y + 230, 150, 38), lambda: None).draw(surf)
        W.Button("Enviar oferta", (x + 28, y + 286, 320, 42), lambda: None).draw(surf)

        rx = x + 380
        W.text(surf, "Ofertas recibidas", (rx, y + 60), 21, S.C_GOLD)
        incoming = [
            tr for tr in game.mp_session.trades
            if tr.get("to_player_id") == game.profile["player_id"] and tr.get("status") == "pending"
        ][:4]
        if not incoming:
            W.text(surf, "No tienes ofertas pendientes.", (rx, y + 100), 18, S.C_DIM)
        for i, tr in enumerate(incoming):
            iy = y + 90 + i * 78
            W.panel(surf, (rx, iy, 340, 70), 205, 8, (70, 76, 110), (20, 24, 36), shadow=False)
            W.text(surf, f"{tr['from_nickname']}: {tr['offer_count']}x {tr['offer_item']} ↔ {tr['request_count']}x {tr['request_item']}", (rx + 10, iy + 8), 15, S.C_TEXT)
            W.Button("Aceptar", (rx, iy + 36, 150, 30), lambda: None).draw(surf)
            W.Button("Rechazar", (rx + 160, iy + 36, 150, 30), lambda: None).draw(surf)

