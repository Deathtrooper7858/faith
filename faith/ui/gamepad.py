"""Soporte universal de mandos (Xbox, PlayStation, genéricos USB/Bluetooth).
Funciona en escritorio (.exe/Python) vía pygame.joystick y en Web/Móvil/APK vía Gamepad API."""
import json
import math
import sys
import pygame


def _radial_deadzone(x: float, y: float, deadzone: float, curve: float = 1.0):
    """Aplica zona muerta radial reescalada para evitar saltos bruscos."""
    mag = math.hypot(x, y)
    if mag <= deadzone or mag <= 1e-6:
        return 0.0, 0.0
    norm = min(1.0, (mag - deadzone) / (1.0 - deadzone))
    if curve != 1.0:
        norm = norm ** curve
    scale = norm / mag
    return x * scale, y * scale


class GamepadManager:
    def __init__(self):
        self._joys = {}
        self._ctrls = {}
        self._ctrl_mod = None
        self._prev_buttons = set()
        self.held_actions = set()
        self.just_pressed = set()
        self.raw_just_pressed = []
        self.move = [0.0, 0.0]
        self.aim = [0.0, 0.0]
        self.connected_name = ""
        self._is_web = (sys.platform == "emscripten" or "pygbag" in sys.modules)
        self._init_pygame_joy()

    def _init_pygame_joy(self):
        try:
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            if not self._is_web:
                try:
                    import pygame._sdl2.controller as sdl_ctrl
                    if not sdl_ctrl.get_init():
                        sdl_ctrl.init()
                    self._ctrl_mod = sdl_ctrl
                except Exception:
                    self._ctrl_mod = None
            self._scan_pygame_joys()
        except Exception:
            pass

    def _scan_pygame_joys(self):
        try:
            cnt = pygame.joystick.get_count()
            for i in range(cnt):
                if self._ctrl_mod and i not in self._ctrls:
                    try:
                        if self._ctrl_mod.is_controller(i):
                            c = self._ctrl_mod.Controller(i)
                            c.init()
                            self._ctrls[i] = c
                            continue
                    except Exception:
                        pass
                if i not in self._joys and i not in self._ctrls:
                    j = pygame.joystick.Joystick(i)
                    j.init()
                    self._joys[i] = j
        except Exception:
            pass

    def handle_event(self, e):
        """Gestiona conexión/desconexión en caliente por USB o Bluetooth."""
        add_evs = tuple(ev for ev in (
            getattr(pygame, "JOYDEVICEADDED", None),
            getattr(pygame, "CONTROLLERDEVICEADDED", None),
        ) if ev is not None)
        rem_evs = tuple(ev for ev in (
            getattr(pygame, "JOYDEVICEREMOVED", None),
            getattr(pygame, "CONTROLLERDEVICEREMOVED", None),
        ) if ev is not None)
        if e.type in add_evs:
            self._scan_pygame_joys()
        elif e.type in rem_evs:
            iid = getattr(e, "instance_id", None)
            for k in list(self._ctrls.keys()):
                try:
                    if self._ctrls[k].id == iid or not self._ctrls[k].attached():
                        del self._ctrls[k]
                except Exception:
                    self._ctrls.pop(k, None)
            for k in list(self._joys.keys()):
                try:
                    if self._joys[k].get_instance_id() == iid:
                        del self._joys[k]
                except Exception:
                    self._joys.pop(k, None)

    def _read_web_pads(self):
        if not self._is_web:
            return []
        try:
            import platform
            win = getattr(platform, "window", None)
            if not win:
                return []
            raw = ""
            try:
                raw = win.eval("window.__faithGetGamepads ? window.__faithGetGamepads() : '[]'")
            except Exception:
                fn = getattr(win, "__faithGetGamepads", None)
                if callable(fn):
                    raw = fn()
            s = str(raw or "")
            if s and s != "[]":
                return json.loads(s)
        except Exception:
            pass
        return []

    def _read_pygame_pads(self):
        pads = []
        if not self._ctrls and not self._joys:
            self._scan_pygame_joys()
        for idx, c in list(self._ctrls.items()):
            try:
                if not c.get_init() or not c.attached():
                    continue
                axes = [
                    max(-1.0, min(1.0, c.get_axis(pygame.CONTROLLER_AXIS_LEFTX) / 32767.0)),
                    max(-1.0, min(1.0, c.get_axis(pygame.CONTROLLER_AXIS_LEFTY) / 32767.0)),
                    max(-1.0, min(1.0, c.get_axis(pygame.CONTROLLER_AXIS_RIGHTX) / 32767.0)),
                    max(-1.0, min(1.0, c.get_axis(pygame.CONTROLLER_AXIS_RIGHTY) / 32767.0)),
                ]
                lt = c.get_axis(pygame.CONTROLLER_AXIS_TRIGGERLEFT) / 32767.0
                rt = c.get_axis(pygame.CONTROLLER_AXIS_TRIGGERRIGHT) / 32767.0
                btns = [
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_A) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_B) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_X) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_Y) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_LEFTSHOULDER) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_RIGHTSHOULDER) else 0,
                    1 if lt > 0.4 else 0,
                    1 if rt > 0.4 else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_BACK) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_START) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_LEFTSTICK) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_RIGHTSTICK) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_DPAD_UP) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_DPAD_DOWN) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_DPAD_LEFT) else 0,
                    1 if c.get_button(pygame.CONTROLLER_BUTTON_DPAD_RIGHT) else 0,
                ]
                pads.append({"index": idx, "id": c.name or "Mando", "axes": axes, "buttons": btns})
            except Exception:
                pass
        if pads:
            return pads
        for idx, j in list(self._joys.items()):
            try:
                if not j.get_init():
                    continue
                n_ax = j.get_numaxes()
                axes = [j.get_axis(a) for a in range(n_ax)]
                n_bt = j.get_numbuttons()
                raw_btns = [1 if j.get_button(b) else 0 for b in range(n_bt)]
                btns = list(raw_btns)
                while len(btns) < 16:
                    btns.append(0)
                # En joysticks DirectInput sin SDL2 GameController, Back/Start suelen estar en 6/7 si hay <= 10 botones
                if n_bt <= 10 and len(raw_btns) >= 8:
                    btns[8] = raw_btns[6]
                    btns[9] = raw_btns[7]
                    btns[6] = 1 if (n_ax > 4 and axes[4] > 0.45) else 0
                    btns[7] = 1 if (n_ax > 5 and axes[5] > 0.45) else 0
                if j.get_numhats() > 0:
                    hx, hy = j.get_hat(0)
                    if hy > 0:
                        btns[12] = 1
                    elif hy < 0:
                        btns[13] = 1
                    if hx < 0:
                        btns[14] = 1
                    elif hx > 0:
                        btns[15] = 1
                pads.append({"index": idx, "id": j.get_name(), "axes": axes, "buttons": btns})
            except Exception:
                pass
        return pads

    def poll(self, binds):
        """Actualiza el estado del mando cada frame."""
        self.held_actions.clear()
        self.just_pressed.clear()
        self.raw_just_pressed.clear()
        self.move = [0.0, 0.0]
        self.aim = [0.0, 0.0]

        pads = self._read_web_pads() if self._is_web else []
        if not pads:
            pads = self._read_pygame_pads()

        if not pads:
            self.connected_name = ""
            self._prev_buttons.clear()
            return

        pad = pads[0]
        self.connected_name = str(pad.get("id", "Mando"))[:36]
        axes = pad.get("axes", [])
        btns = pad.get("buttons", [])

        if len(axes) >= 2:
            mx, my = _radial_deadzone(float(axes[0]), float(axes[1]), 0.20, curve=1.0)
            self.move[0] = max(-1.0, min(1.0, mx))
            self.move[1] = max(-1.0, min(1.0, my))
        if len(axes) >= 4:
            ax, ay = _radial_deadzone(float(axes[2]), float(axes[3]), 0.22, curve=1.35)
            self.aim[0] = max(-1.0, min(1.0, ax))
            self.aim[1] = max(-1.0, min(1.0, ay))

        down_btns = {i for i, v in enumerate(btns) if (float(v) > 0.45 if isinstance(v, float) else bool(v))}
        newly = down_btns - self._prev_buttons
        self.raw_just_pressed = sorted(newly)
        self._prev_buttons = down_btns

        for action, btn_idx in binds.items():
            if btn_idx in down_btns:
                self.held_actions.add(action)
            if btn_idx in newly:
                self.just_pressed.add(action)
