"""Pruebas unitarias para los controles táctiles de Android."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from faith.ui.touch_controls import TouchControls
from faith import settings as S


class FakePlayer:
    def __init__(self):
        self.x, self.y = 100, 100
        self.fx, self.fy = 1, 0
        self.dashed = False
        self.ate = False
        self.used = False

    def dash(self):
        self.dashed = True

    def eat_held(self):
        self.ate = True

    def use(self, level, wx, wy):
        self.used = True


class FakeInvUI:
    def __init__(self):
        self.open = False

    def show(self, game):
        self.open = True

    def close(self, game):
        self.open = False


class FakeGame:
    def __init__(self):
        self.state = "play"
        self.level = None
        self.fade_job = None
        self.player = FakePlayer()
        self.inv_ui = FakeInvUI()
        self.focus = None
        self.interacted = False

    def interact(self):
        self.interacted = True


class TestTouchControls(unittest.TestCase):
    def setUp(self):
        self.touch = TouchControls()
        self.touch.is_apk = True
        self.touch.enabled = True
        self.touch.visible = True
        self.game = FakeGame()

    def test_desktop_default_disabled(self):
        touch = TouchControls()
        # En entorno de pruebas en PC, debe estar desactivado por defecto
        self.assertFalse(touch.is_apk)
        self.assertFalse(touch.enabled)
        self.assertFalse(touch.visible)

    def test_joystick_movement(self):
        jx, jy = self.touch.joy_center
        # Tocar a la derecha del joystick
        self.touch._on_touch_down(1, (jx + 50, jy), self.game)
        self.assertAlmostEqual(self.touch.move_vector[0], 1.0, delta=0.5)
        self.assertAlmostEqual(self.touch.move_vector[1], 0.0, delta=0.2)

        # Mover hacia arriba
        self.touch._on_touch_motion(1, (jx, jy - 70), self.game)
        self.assertAlmostEqual(self.touch.move_vector[1], -1.0, delta=0.2)

        # Soltar
        self.touch._on_touch_up(1, (jx, jy - 70), self.game)
        self.assertEqual(self.touch.move_vector, [0.0, 0.0])
        self.assertEqual(self.touch.knob_pos, list(self.touch.joy_center))

    def test_action_buttons(self):
        # Botón dash
        dash_btn = next(b for b in self.touch.buttons if b["id"] == "dash")
        self.touch._on_touch_down(2, dash_btn["pos"], self.game)
        self.assertTrue(self.game.player.dashed)

        # Botón inventario
        inv_btn = next(b for b in self.touch.buttons if b["id"] == "inv")
        self.touch._on_touch_down(3, inv_btn["pos"], self.game)
        self.assertTrue(self.game.inv_ui.open)

        # Botón comer
        eat_btn = next(b for b in self.touch.buttons if b["id"] == "eat")
        self.touch._on_touch_down(4, eat_btn["pos"], self.game)
        self.assertTrue(self.game.player.ate)

        # Botón interactuar
        interact_btn = next(b for b in self.touch.buttons if b["id"] == "interact")
        self.touch._on_touch_down(5, interact_btn["pos"], self.game)
        self.assertTrue(self.game.interacted)

    def test_attack_isolation(self):
        # Joystick no debe activar ataque
        jx, jy = self.touch.joy_center
        self.touch._on_touch_down(10, (jx + 30, jy), self.game)
        self.assertFalse(self.game.player.used)
        self.touch._on_touch_motion(10, (jx + 50, jy), self.game)
        self.assertFalse(self.game.player.used)
        self.touch._on_touch_up(10, (jx + 50, jy), self.game)

        # Botones de no-ataque no deben activar ataque
        for bid in ("dash", "eat", "inv", "interact", "pause"):
            btn = next(b for b in self.touch.buttons if b["id"] == bid)
            self.game.player.used = False
            self.touch._on_touch_down(20, btn["pos"], self.game)
            self.assertFalse(self.game.player.used, f"Button {bid} triggered attack!")
            self.touch._on_touch_up(20, btn["pos"], self.game)

        # Únicamente el botón de ataque debe activar ataque
        attack_btn = next(b for b in self.touch.buttons if b["id"] == "attack")
        self.touch._on_touch_down(30, attack_btn["pos"], self.game)
        self.assertTrue(self.game.player.used)
        self.touch._on_touch_up(30, attack_btn["pos"], self.game)
        self.assertFalse(self.touch.attack_held)

    def test_is_touch_in_controls(self):
        jx, jy = self.touch.joy_center
        self.assertTrue(self.touch.is_touch_in_controls((jx, jy)))
        for btn in self.touch.buttons:
            self.assertTrue(self.touch.is_touch_in_controls(btn["pos"]))
        # Centro de la pantalla (área de juego en el mundo) no debe ser control táctil
        self.assertFalse(self.touch.is_touch_in_controls((S.SCREEN_W // 2, S.SCREEN_H // 2)))


class TestMobileOverlaysAndGamepad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        import pygame
        pygame.init()
        pygame.display.set_mode((S.SCREEN_W, S.SCREEN_H))

    def _make_game(self):
        from faith.game import Game
        g = Game()
        g.new_game()
        return g

    def _finger_tap(self, game, px, py):
        import pygame
        fx, fy = px / S.SCREEN_W, py / S.SCREEN_H
        game.handle_event(pygame.event.Event(pygame.FINGERDOWN, {"x": fx, "y": fy, "finger_id": 1}))
        # Simular ratón sintético que SDL2/Android WebView emite tras FINGERDOWN
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (px, py), "button": 1}))
        game.handle_event(pygame.event.Event(pygame.FINGERUP, {"x": fx, "y": fy, "finger_id": 1}))
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": (px, py), "button": 1}))

    def test_toggle_touch_in_options_no_double_flip(self):
        g = self._make_game()
        g.touch.enabled = False
        g.touch.visible = False
        g.touch._user_disabled = True
        g.show_controls = True
        # Botón Táctil en OptionsControlsOverlay: (x + 544, y + 60, 140, 34)
        ox = (S.SCREEN_W - 880) // 2
        oy = (S.SCREEN_H - 590) // 2
        self._finger_tap(g, ox + 544 + 70, oy + 60 + 17)
        self.assertTrue(g.touch.enabled)
        self.assertTrue(g.touch.visible)
        self.assertFalse(g.touch._user_disabled)
        # Segundo toque lo vuelve a desactivar limpiamente
        self._finger_tap(g, ox + 544 + 70, oy + 60 + 17)
        self.assertFalse(g.touch.enabled)

    def test_close_all_overlays_by_touch(self):
        g = self._make_game()
        g.touch.enabled = True
        g.touch.visible = True

        # 1. OptionsControlsOverlay
        g.show_controls = True
        ox = (S.SCREEN_W - 880) // 2
        oy = (S.SCREEN_H - 590) // 2
        self._finger_tap(g, ox + 880 - 60, oy + 30)
        self.assertFalse(g.show_controls)

        # 2. WorldMapOverlay
        g.world_map.open = True
        mx = (S.SCREEN_W - 760) // 2
        my = (S.SCREEN_H - 560) // 2
        self._finger_tap(g, mx + 760 - 58, my + 30)
        self.assertFalse(g.world_map.open)

        # 3. QuestPartyOverlay
        g.quest_ui.open = True
        self._finger_tap(g, S.SCREEN_W // 2 + 355, 127)
        self.assertFalse(g.quest_ui.open)

        # 4. TradeOverlay
        g.trade_ui.open = True
        tx = (S.SCREEN_W - 760) // 2
        ty = (S.SCREEN_H - 440) // 2
        self._finger_tap(g, tx + 760 - 63, ty + 30)
        self.assertFalse(g.trade_ui.open)

        # 5. NPCDialogOverlay
        if g.npcs:
            g.npc_dialog.show(g.npcs[0])
            self.assertTrue(g.npc_dialog.open)
            nx = (S.SCREEN_W - 600) // 2
            ny = (S.SCREEN_H - 440) // 2
            self._finger_tap(g, nx + 600 - 72, ny + 30)
            self.assertFalse(g.npc_dialog.open)

        # 6. InventoryUI
        g.inv_ui.show(g)
        self.assertTrue(g.inv_ui.open)
        self._finger_tap(g, g.inv_ui.close_btn.centerx, g.inv_ui.close_btn.centery)
        self.assertFalse(g.inv_ui.open)

        # 7. ChatOverlay
        g.chat_ui.open = True
        g.chat_ui.text = "hola"
        self._finger_tap(g, g.chat_ui._close_rect.centerx, g.chat_ui._close_rect.centery)
        self.assertFalse(g.chat_ui.open)

    def test_mouse_touch_without_fingerdown_works(self):
        import pygame
        g = self._make_game()
        g.touch.enabled = False
        g.touch.visible = False
        g.touch._user_disabled = True
        g.touch.last_finger_time = 0.0
        g.show_controls = True
        ox = (S.SCREEN_W - 880) // 2
        oy = (S.SCREEN_H - 590) // 2
        g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (ox + 544 + 70, oy + 60 + 17), "button": 1, "touch": True}))
        self.assertTrue(g.touch.enabled)
        self.assertTrue(g.touch.visible)

    def test_gamepad_menu_click_not_dropped_by_touch(self):
        import time
        g = self._make_game()
        g.touch.enabled = True
        g.touch.last_finger_time = time.time()
        g.world_map.open = True
        mx = (S.SCREEN_W - 760) // 2
        my = (S.SCREEN_H - 560) // 2
        g.gp_cursor = [float(mx + 760 - 58), float(my + 30)]
        g.gamepad.just_pressed = {"attack"}
        self.assertTrue(g._update_gamepad_pointer(0.016))
        self.assertFalse(g.world_map.open)

    def test_options_coords_and_cancel_listening_by_touch(self):
        import pygame
        g = self._make_game()
        g.show_controls = True
        ox = (S.SCREEN_W - 880) // 2
        oy = (S.SCREEN_H - 590) // 2
        # Activar Coords con FINGERDOWN en píxeles (> 1.0)
        g.prefs["show_coords"] = False
        g.handle_event(pygame.event.Event(pygame.FINGERDOWN, {"x": float(ox + 419), "y": float(oy + 84), "finger_id": 2}))
        self.assertTrue(g.prefs["show_coords"])
        # Tocar una fila de keybind entra en listening_action, y otro toque lo cancela sin atrapar al usuario
        g.handle_event(pygame.event.Event(pygame.FINGERDOWN, {"x": float(ox + 28 + 250), "y": float(oy + 118 + 20), "finger_id": 2}))
        self.assertIsNotNone(g.options_ui.listening_action)
        g.handle_event(pygame.event.Event(pygame.FINGERDOWN, {"x": float(ox + 100), "y": float(oy + 100), "finger_id": 2}))
        self.assertIsNone(g.options_ui.listening_action)

    def test_gamepad_radial_deadzone_and_hot_unplug(self):
        from faith.ui.gamepad import GamepadManager, _radial_deadzone
        self.assertEqual(_radial_deadzone(0.1, 0.1, 0.20), (0.0, 0.0))
        rx, ry = _radial_deadzone(0.6, 0.0, 0.20)
        self.assertAlmostEqual(rx, 0.5, places=4)
        self.assertAlmostEqual(ry, 0.0, places=4)

        gm = GamepadManager()
        gm.connected_name = "Xbox Controller"
        gm.held_actions = {"attack"}
        gm._prev_buttons = {0}
        gm._is_web = True
        gm._read_web_pads = lambda: []
        gm._read_pygame_pads = lambda: []
        gm.poll({"attack": 0})
        self.assertEqual(gm.connected_name, "")
        self.assertEqual(gm.held_actions, set())
        self.assertEqual(gm._prev_buttons, set())

    def test_offline_friendly_error_message(self):
        from faith.game import _friendly_net_error
        msg = _friendly_net_error(RuntimeError("TypeError: Failed to fetch"))
        self.assertIn("Sin conexión a internet", msg)
        self.assertIn("solitario", msg)

    def test_hud_pointer_buttons_open_menus(self):
        import pygame
        g = self._make_game()
        g.touch.enabled = False
        btns = dict((bid, rect) for bid, _lbl, rect in g.hud.quick_buttons(g))
        self.assertIn("inv", btns)
        self.assertIn("quests", btns)
        # Clic con puntero en Mochila
        g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": btns["inv"].center, "button": 1}))
        self.assertTrue(g.inv_ui.open)
        g.inv_ui.open = False
        # Clic con cursor virtual de mando en Misiones
        g.gp_cursor_active = True
        g.gp_cursor = [float(btns["quests"].centerx), float(btns["quests"].centery)]
        g.gamepad.just_pressed = {"attack"}
        self.assertTrue(g._update_gamepad_pointer(0.016))
        self.assertTrue(g.quest_ui.open)

    def test_gamepad_synth_events_ignored_by_touch_controls(self):
        import pygame
        g = self._make_game()
        g.touch.enabled = True
        ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (120, S.SCREEN_H - 120), "button": 1, "gp_synth": True})
        self.assertFalse(g.touch.handle_event(ev, g))
        self.assertIsNone(g.touch.joy_finger)

    def test_gamepad_web_poll_and_cursor_hides_on_move(self):
        from faith.ui.gamepad import GamepadManager
        gm = GamepadManager()
        gm._is_web = True
        gm._read_web_pads = lambda: [{
            "index": 0,
            "id": "DualSense Wireless Controller",
            "axes": [0.8, 0.0, 0.0, 0.0],
            "buttons": [1, 0, 0, 0, 0, 0, 0.2, 0.9, 0, 0, 0, 0, 0, 0, 0, 0],
        }]
        gm.poll({"attack": 0, "run": 6, "drop": 7})
        self.assertEqual(gm.connected_name, "DualSense Wireless Controller")
        self.assertIn("attack", gm.just_pressed)
        self.assertNotIn("run", gm.held_actions)
        self.assertIn("drop", gm.held_actions)
        self.assertGreater(gm.move[0], 0.5)

        g = self._make_game()
        g.gp_cursor_active = True
        g.gamepad.move = [0.8, 0.0]
        g.gamepad.aim = [0.0, 0.0]
        g.gamepad.just_pressed = set()
        g.gamepad.held_actions = set()
        g._update_gamepad_pointer(0.016)
        self.assertFalse(g.gp_cursor_active)


if __name__ == "__main__":
    unittest.main()
