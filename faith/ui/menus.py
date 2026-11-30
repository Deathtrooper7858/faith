"""Menú principal, pausa, controles y pantalla de muerte."""
import math
import pygame
from .. import audio, settings as S
from . import widgets as W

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
    def __init__(self, has_save, on_new, on_continue, on_quit, on_controls, on_multiplayer=None):
        cx = S.SCREEN_W // 2
        y = 310 if has_save else 330
        self.buttons = []
        if has_save:
            self.buttons.append(W.Button("Continuar (Local)", (cx - 160, y, 320, 48), on_continue))
            y += 58
        self.buttons.append(W.Button("Nueva partida (Local)", (cx - 160, y, 320, 48), on_new))
        y += 58
        if on_multiplayer:
            self.buttons.append(W.Button("Multijugador (En línea)", (cx - 160, y, 320, 48), on_multiplayer))
            y += 58
        self.buttons.append(W.Button("Controles", (cx - 160, y, 320, 48), on_controls))
        y += 58
        self.buttons.append(W.Button("Salir", (cx - 160, y, 320, 48), on_quit))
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
            pos = (int(e.x * S.SCREEN_W), int(e.y * S.SCREEN_H))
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
        surf.blit(_dim(120, (6, 8, 18)), (0, 0))
        cx = S.SCREEN_W // 2
        bob = math.sin(self.t * 1.6) * 4
        W.text(surf, "FAITH", (cx, 120 + bob), 128, (255, 226, 130), "midtop")
        W.text(surf, "OF SURVIVING", (cx, 232 + bob), 56, (236, 236, 244), "midtop")
        for b in self.buttons:
            b.draw(surf)
        tip = TIPS[int(self.t / 6) % len(TIPS)]
        W.text(surf, tip, (cx, S.SCREEN_H - 50), 24, S.C_DIM, "midbottom")
        W.text(surf, "v2.0", (S.SCREEN_W - 12, S.SCREEN_H - 10), 20, (90, 94, 120), "bottomright")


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
            W.Button("Controles", (cx - 150, y + 104, 300, 46), on_controls),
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
            pos = (int(e.x * S.SCREEN_W), int(e.y * S.SCREEN_H))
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


class _InputBox:
    """Campo de texto simple para el lobby multijugador."""

    def __init__(self, rect, placeholder="", text="", max_len=24, masked=False):
        self.rect = pygame.Rect(rect)
        self.placeholder = placeholder
        self.text = text
        self.max_len = max_len
        self.masked = masked
        self.focused = False

    def click(self, pos):
        self.focused = self.rect.collidepoint(pos)
        if self.focused:
            import sys
            if sys.platform == "emscripten":
                try:
                    import platform
                    val = platform.window.prompt(self.placeholder or "Ingresa texto:", self.text)
                    if val is not None:
                        self.text = str(val)[:self.max_len]
                except Exception:
                    pass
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
        self.rooms = []
        self.room_buttons = []
        self.status = "Listo para conectar"
        self.status_color = S.C_DIM
        self.busy = False

    def _sync_nick(self):
        self.on_nick_change(self.nick_box.text)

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

    def set_rooms(self, rooms):
        self.rooms = [r for r in (rooms or []) if not r.get("is_general")][:6]
        self.room_buttons = []
        x, y = self.px + 30, self.py + 162
        for i, r in enumerate(self.rooms):
            ry = y + i * 58
            btn = W.Button("Entrar", (x + 365, ry + 8, 95, 34), lambda room=r: self._click_room(room))
            self.room_buttons.append((r, btn))

    def _click_room(self, room):
        if self.busy:
            return
        self._sync_nick()
        if room.get("is_private"):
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
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.on_back()
            return True
        for box in self.inputs:
            if box.key_event(e):
                if box is self.nick_box:
                    self._sync_nick()
                return True
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = (int(e.x * S.SCREEN_W), int(e.y * S.SCREEN_H))
        if pos:
            for box in self.inputs:
                box.click(pos)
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
                W.text(surf, f"{r.get('name', 'Sala')}{lock}", (x + 42, ry + 7), 22, S.C_TEXT)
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
            W.Button("Volver", (x + 200, y + 382, 160, 36), on_back),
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

    def set_status(self, msg, color=S.C_DIM):
        self.status = msg
        self.status_color = color

    def update(self, dt):
        m = pygame.mouse.get_pos()
        for b in self.buttons:
            b.update(dt, m)

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.on_back()
            return True
        if e.type == pygame.KEYDOWN and e.key == pygame.K_RETURN and not self.busy:
            self._click_login()
            return True
        for box in self.inputs:
            if box.key_event(e):
                return True
        pos = None
        if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 1) == 1:
            pos = e.pos
        elif hasattr(pygame, "FINGERDOWN") and e.type == pygame.FINGERDOWN:
            pos = (int(e.x * S.SCREEN_W), int(e.y * S.SCREEN_H))
        if pos:
            for box in self.inputs:
                box.click(pos)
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


class ChatOverlay:
    """Chat en tiempo real dentro de salas multijugador (PC y Android)."""

    def __init__(self):
        self.open = False
        self.text = ""

    def toggle_or_prompt(self, mp_session):
        import sys
        if sys.platform == "emscripten":
            try:
                import platform
                val = platform.window.prompt("Mensaje de chat:", "")
                if val and val.strip():
                    mp_session.send_chat(val.strip())
            except Exception:
                pass
            return
        self.open = not self.open
        if not self.open:
            self.text = ""

    def handle_event(self, e, mp_session):
        if not self.open or e.type != pygame.KEYDOWN:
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
        msgs = (messages or [])[-6:]
        x = 18
        base_y = 140 if is_apk else (S.SCREEN_H - 130)
        if msgs or self.open:
            h = max(32, len(msgs) * 22 + 12)
            y = base_y if is_apk else (base_y - h)
            W.panel(surf, (x, y, 420, h), 145, 8, (70, 78, 108), (12, 14, 24), shadow=False)
            for i, m in enumerate(msgs):
                nick = m.get("nickname", "Jugador")
                txt = m.get("message", "")
                W.text(surf, f"{nick}: {txt}"[:56], (x + 10, y + 6 + i * 22), 18, S.C_TEXT)
        if self.open:
            iy = (base_y + max(32, len(msgs) * 22 + 12) + 6) if is_apk else (base_y + 4)
            W.panel(surf, (x, iy, 420, 32), 220, 8, S.C_GOLD, (18, 22, 34), shadow=False)
            shown = self.text + "|"
            W.text(surf, f"Chat: {shown}", (x + 10, iy + 7), 19, S.C_GOLD)
        elif not is_apk:
            W.text(surf, "[T] Chat", (x + 4, base_y + 8), 16, S.C_DIM)

