"""Soporte universal de mandos (Xbox, PlayStation, genéricos USB/Bluetooth).
Funciona en escritorio (.exe/Python) vía pygame.joystick y en Web/Móvil/APK vía Gamepad API."""
import json
import sys
import pygame


class GamepadManager:
    def __init__(self):
        self._joys = {}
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
            self._scan_pygame_joys()
        except Exception:
            pass

    def _scan_pygame_joys(self):
        try:
            cnt = pygame.joystick.get_count()
            for i in range(cnt):
                if i not in self._joys:
                    j = pygame.joystick.Joystick(i)
                    j.init()
                    self._joys[i] = j
        except Exception:
            pass

    def handle_event(self, e):
        """Gestiona conexión/desconexión en caliente por USB o Bluetooth."""
        if not hasattr(pygame, "JOYDEVICEADDED"):
            return
        if e.type == pygame.JOYDEVICEADDED:
            self._scan_pygame_joys()
        elif e.type == pygame.JOYDEVICEREMOVED:
            iid = getattr(e, "instance_id", None)
            for k in list(self._joys.keys()):
                try:
                    if self._joys[k].get_instance_id() == iid:
                        del self._joys[k]
                except Exception:
                    del self._joys[k]

    def _read_web_pads(self):
        if not self._is_web:
            return []
        try:
            import platform
            win = getattr(platform, "window", None)
            fn = getattr(win, "__faithGetGamepads", None) if win else None
            if callable(fn):
                raw = fn()
                if isinstance(raw, str) and raw:
                    return json.loads(raw)
        except Exception:
            pass
        return []

    def _read_pygame_pads(self):
        pads = []
        if not self._joys:
            self._scan_pygame_joys()
        for idx, j in list(self._joys.items()):
            try:
                if not j.get_init():
                    continue
                n_ax = j.get_numaxes()
                axes = [j.get_axis(a) for a in range(n_ax)]
                n_bt = j.get_numbuttons()
                btns = [1 if j.get_button(b) else 0 for b in range(n_bt)]
                # Mapear gatillos analógicos (ejes 4 y 5 en SDL2) a botones 6 y 7 si hace falta
                if len(btns) >= 8:
                    if n_ax > 4 and axes[4] > 0.45:
                        btns[6] = 1
                    if n_ax > 5 and axes[5] > 0.45:
                        btns[7] = 1
                # Mapear D-pad hat(0) a botones 12-15 si existen
                if j.get_numhats() > 0:
                    hx, hy = j.get_hat(0)
                    while len(btns) < 16:
                        btns.append(0)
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

        deadzone = 0.22
        if len(axes) >= 2:
            lx = float(axes[0])
            ly = float(axes[1])
            if abs(lx) > deadzone:
                self.move[0] = max(-1.0, min(1.0, lx))
            if abs(ly) > deadzone:
                self.move[1] = max(-1.0, min(1.0, ly))
        if len(axes) >= 4:
            rx = float(axes[2])
            ry = float(axes[3])
            if abs(rx) > deadzone:
                self.aim[0] = max(-1.0, min(1.0, rx))
            if abs(ry) > deadzone:
                self.aim[1] = max(-1.0, min(1.0, ry))

        down_btns = {i for i, v in enumerate(btns) if v}
        newly = down_btns - self._prev_buttons
        self.raw_just_pressed = sorted(newly)
        self._prev_buttons = down_btns

        for action, btn_idx in binds.items():
            if btn_idx in down_btns:
                self.held_actions.add(action)
            if btn_idx in newly:
                self.just_pressed.add(action)
