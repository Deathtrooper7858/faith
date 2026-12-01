"""Pruebas unitarias y de integración para el módulo multijugador Supabase."""
import os
import tempfile
import unittest

from faith.net import config
from faith.net.supabase_client import SupabaseError, SupabaseRestClient
from faith.net.sync import RemotePlayer, level_loc_key


class TestNetConfig(unittest.TestCase):
    def test_password_hash(self):
        h1 = config.hash_room_password("secreto123")
        h2 = config.hash_room_password("secreto123")
        h3 = config.hash_room_password("otro")
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, h3)
        self.assertEqual(config.hash_room_password(""), "")

    def test_profile_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("FAITH_SAVE_DIR")
            os.environ["FAITH_SAVE_DIR"] = tmp
            try:
                p = config.load_player_profile()
                self.assertTrue(p["player_id"])
                config.save_player_profile(p["player_id"], "TesterQA")
                p2 = config.load_player_profile()
                self.assertEqual(p2["player_id"], p["player_id"])
                self.assertEqual(p2["nickname"], "TesterQA")
            finally:
                if old is None:
                    os.environ.pop("FAITH_SAVE_DIR", None)
                else:
                    os.environ["FAITH_SAVE_DIR"] = old


class TestRemotePlayer(unittest.TestCase):
    def test_interpolation(self):
        rp = RemotePlayer({"player_id": "p1", "nickname": "Ana", "x": 0, "y": 0})
        rp.apply_snapshot({"player_id": "p1", "x": 100, "y": 50, "level_loc": "overworld"})
        rp.update(0.1)
        self.assertGreater(rp.x, 0.0)
        self.assertLess(rp.x, 100.0)


class TestSupabaseLive(unittest.TestCase):
    def test_general_room_and_custom_room_flow(self):
        client = SupabaseRestClient()
        if not client.configured:
            self.skipTest("Supabase no configurado en el entorno")
        try:
            gen = client.get_general_room()
            self.assertIsNotNone(gen)
            self.assertEqual(gen["code"], "GENERAL")
            self.assertTrue(gen["is_general"])

            # Crear sala temporal privada, validar contraseña y limpiar
            room = client.create_room("Sala QA Test", 12345, max_players=4, is_private=True, password="clave", created_by="qa")
            try:
                with self.assertRaises(SupabaseError):
                    client.join_room_by_code(room["code"], "incorrecta")
                joined = client.join_room_by_code(room["code"], "clave")
                self.assertEqual(joined["id"], room["id"])

                # Sincronizar nodo removido, estructura y chat
                client.push_removed_nodes(room["id"], "overworld", [(3, 4)])
                client.upsert_structures(room["id"], "overworld", [{"k": "chest", "tx": 5, "ty": 6, "items": []}], "qa")
                client.send_chat_message(room["id"], "qa-p1", "TesterQA", "Hola mundo")
                snap = client.fetch_world_level(room["id"], "overworld")
                msgs = client.fetch_chat_messages(room["id"])
                self.assertTrue(any(r["tx"] == 3 and r["ty"] == 4 for r in snap["removed"]))
                self.assertTrue(any(s["tx"] == 5 and s["ty"] == 6 for s in snap["structs"]))
                self.assertTrue(any(m["message"] == "Hola mundo" for m in msgs))

                # Validación de Auth
                with self.assertRaises(SupabaseError):
                    client.sign_up("invalido", "123", "Tester")
            finally:
                client._request_sync("DELETE", "rooms", f"id=eq.{room['id']}", prefer="return=minimal")
        finally:
            client.close()

    def test_remote_player_rest_fallback_unfreezes(self):
        from faith.net.sync import RemotePlayer
        rp = RemotePlayer({"player_id": "p2", "nickname": "Ally", "x": 100.0, "y": 100.0})
        rp.apply_snapshot({"x": 100.0, "y": 100.0, "vx": 0.0, "vy": 0.0})
        for _ in range(90):
            rp.update(1 / 60.0)
        self.assertGreaterEqual(rp._pkt_age, 1.2)
        rp.apply_snapshot({"x": 220.0, "y": 140.0, "vx": 0.0, "vy": 0.0})
        for _ in range(30):
            rp.update(1 / 60.0)
        self.assertGreater(rp.x, 200.0)


if __name__ == "__main__":
    unittest.main()
