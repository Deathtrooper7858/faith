"""Cliente REST ligero para Supabase (sin dependencias externas, no bloqueante).

Usa conexiones HTTPS persistentes en un pool en segundo plano en escritorio,
y puente asyncio/fetch en Pygbag (WebAssembly / Android WebView).
"""
import asyncio
import http.client
import json
import random
import string
import sys
import threading
import urllib.parse

from . import config


class SupabaseError(Exception):
    """Error de comunicación o validación con Supabase."""


class _AsyncFuture:
    """Futuro ligero compatible con el bucle asyncio de Pygbag/Emscripten."""

    def __init__(self):
        self._done = False
        self._res = None
        self._err = None

    def set_result(self, val):
        self._res = val
        self._done = True

    def set_exception(self, err):
        self._err = err
        self._done = True

    def done(self):
        return self._done

    def result(self):
        if self._err is not None:
            raise self._err
        return self._res


class SupabaseRestClient:
    """Cliente REST para PostgREST de Supabase con keep-alive y ejecución asíncrona."""

    def __init__(self, url=None, key=None):
        cfg_url, cfg_key = config.get_supabase_config()
        self.url = (url or cfg_url).rstrip("/")
        self.key = key or cfg_key
        parsed = urllib.parse.urlparse(self.url) if self.url else None
        self._scheme = parsed.scheme if parsed else "https"
        self._host = parsed.netloc if parsed else ""
        self._base_path = (parsed.path or "").rstrip("/") if parsed else ""
        self._is_web = sys.platform == "emscripten"
        self._local = threading.local()
        if self._is_web:
            self._executor = None
        else:
            from concurrent.futures import ThreadPoolExecutor
            self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="supabase-net")
        self._closed = False
        self.access_token = None
        self.refresh_token = ""
        self.on_tokens_updated = None

    @property
    def configured(self):
        return bool(self._host and self.key)

    def close(self):
        self._closed = True
        self._reset_conn()
        if self._executor is not None:
            self._executor.shutdown(wait=False)

    def _get_conn(self):
        conn = getattr(self._local, "conn", None)
        if conn is None:
            if self._scheme == "http":
                conn = http.client.HTTPConnection(self._host, timeout=8)
            else:
                conn = http.client.HTTPSConnection(self._host, timeout=8)
            self._local.conn = conn
        return conn

    def _reset_conn(self):
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._local.conn = None

    def _auth_bearer(self):
        return self.access_token or self.key

    def _request_web_xhr(self, method, full_url, body=None, prefer=None):
        """Petición HTTP en Pygbag/Android WebView usando XMLHttpRequest vía puente JS."""
        import platform
        xhr = platform.window.eval("new XMLHttpRequest()")
        xhr.open(method, full_url, False)
        xhr.setRequestHeader("apikey", self.key)
        xhr.setRequestHeader("Authorization", f"Bearer {self._auth_bearer()}")
        xhr.setRequestHeader("Content-Type", "application/json")
        xhr.setRequestHeader("Accept", "application/json")
        if prefer:
            xhr.setRequestHeader("Prefer", prefer)
        payload = json.dumps(body, separators=(",", ":")) if body is not None else None
        xhr.send(payload)
        if xhr.status >= 400 or xhr.status == 0:
            raise SupabaseError(f"HTTP {xhr.status}: {str(xhr.responseText)[:240]}")
        txt = str(xhr.responseText or "")
        return json.loads(txt) if txt else None

    def _raw_http(self, method, path, full_url, body=None, prefer=None, _retried=False):
        if not self.configured:
            raise SupabaseError("Supabase no está configurado (.env / variables de entorno).")
        if self._is_web:
            return self._request_web_xhr(method, full_url, body, prefer)

        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self._auth_bearer()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer

        payload = json.dumps(body, separators=(",", ":")).encode("utf-8") if body is not None else None

        last_err = None
        for attempt in range(2):
            conn = self._get_conn()
            try:
                conn.request(method, path, body=payload, headers=headers)
                resp = conn.getresponse()
                raw = resp.read()
                if resp.status == 401 and not _retried and self.access_token and "/auth/v1/" not in path:
                    if self._try_refresh_or_clear_sync():
                        return self._raw_http(method, path, full_url, body, prefer, _retried=True)
                if resp.status >= 400:
                    msg = raw.decode("utf-8", errors="replace")
                    raise SupabaseError(f"HTTP {resp.status}: {msg[:240]}")
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
            except (http.client.HTTPException, OSError, TimeoutError) as ex:
                last_err = ex
                self._reset_conn()
                if attempt == 0:
                    continue
                raise SupabaseError(f"Error de red: {ex}") from ex
        raise SupabaseError(f"Error de red: {last_err}")

    def _try_refresh_or_clear_sync(self):
        if self.refresh_token:
            try:
                res = self.refresh_auth(self.refresh_token)
                if res and res.get("access_token"):
                    self.access_token = res["access_token"]
                    self.refresh_token = res.get("refresh_token") or self.refresh_token
                    if callable(self.on_tokens_updated):
                        self.on_tokens_updated(res)
                    return True
            except Exception:
                pass
        self.access_token = None
        return True

    async def _try_refresh_or_clear_async(self):
        if self.refresh_token:
            try:
                full_url = f"{self.url}/auth/v1/token?grant_type=refresh_token"
                res = await self._raw_http_async("POST", full_url, {"refresh_token": self.refresh_token}, None, _retried=True)
                if res and res.get("access_token"):
                    self.access_token = res["access_token"]
                    self.refresh_token = res.get("refresh_token") or self.refresh_token
                    if callable(self.on_tokens_updated):
                        self.on_tokens_updated(res)
                    return True
            except Exception:
                pass
        self.access_token = None
        return True

    def _request_sync(self, method, table_or_path, query="", body=None, prefer=None):
        path = f"{self._base_path}/rest/v1/{table_or_path.lstrip('/')}"
        full_url = f"{self.url}/rest/v1/{table_or_path.lstrip('/')}"
        if query:
            path = f"{path}?{query}"
            full_url = f"{full_url}?{query}"
        return self._raw_http(method, path, full_url, body, prefer)

    async def _raw_http_async(self, method, full_url, body=None, prefer=None, _retried=False):
        """Petición HTTP 100% asíncrona (fetch) sin bloquear el hilo principal en Web/APK."""
        if not self.configured:
            raise SupabaseError("Supabase no está configurado (.env / variables de entorno).")
        import platform
        win = getattr(platform, "window", None)
        has_bridge = False
        if win is not None:
            try:
                has_bridge = bool(win.eval("Boolean(window.__faithHttpStart && window.__faithHttpPoll)"))
            except Exception:
                has_bridge = False
        if not has_bridge:
            return self._request_web_xhr(method, full_url, body, prefer)
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self._auth_bearer()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        payload = json.dumps(body, separators=(",", ":")) if body is not None else ""
        js_call = (
            f"window.__faithHttpStart({json.dumps(method)}, {json.dumps(full_url)}, "
            f"{json.dumps(json.dumps(headers))}, {json.dumps(payload)})"
        )
        req_id = int(win.eval(js_call))
        for _ in range(1200):  # máx ~15s
            raw_val = win.eval(f"window.__faithHttpPoll({req_id})")
            raw_res = str(raw_val) if raw_val is not None else ""
            if raw_res and raw_res != "null":
                res = json.loads(raw_res)
                if res.get("err"):
                    raise SupabaseError(f"Error de red: {res['err']}")
                st = int(res.get("status", 0))
                txt = str(res.get("text") or "")
                if st == 401 and not _retried and self.access_token and "/auth/v1/" not in full_url:
                    await self._try_refresh_or_clear_async()
                    return await self._raw_http_async(method, full_url, body, prefer, _retried=True)
                if st >= 400 or st == 0:
                    raise SupabaseError(f"HTTP {st}: {txt[:240]}")
                return json.loads(txt) if txt else None
            await asyncio.sleep(0.012)
        raise SupabaseError("Timeout de red en Supabase")

    async def _request_async(self, method, table_or_path, query="", body=None, prefer=None):
        full_url = f"{self.url}/rest/v1/{table_or_path.lstrip('/')}"
        if query:
            full_url = f"{full_url}?{query}"
        return await self._raw_http_async(method, full_url, body, prefer)

    def _auth_request(self, method, endpoint, body=None):
        path = f"{self._base_path}/auth/v1/{endpoint.lstrip('/')}"
        full_url = f"{self.url}/auth/v1/{endpoint.lstrip('/')}"
        return self._raw_http(method, path, full_url, body, None)

    # ── Autenticación (Supabase Auth) ──────────────────────────────────────
    def sign_up(self, email, password, nickname="Superviviente"):
        clean_email = (email or "").strip().lower()
        if "@" not in clean_email or len(password or "") < 6:
            raise SupabaseError("Ingresa un correo válido y contraseña de al menos 6 caracteres.")
        res = self._auth_request(
            "POST",
            "signup",
            {"email": clean_email, "password": password, "data": {"nickname": (nickname or "Superviviente").strip()[:18]}},
        )
        if res and res.get("access_token"):
            self.access_token = res["access_token"]
        return res

    def sign_in(self, email, password):
        clean_email = (email or "").strip().lower()
        if "@" not in clean_email or not password:
            raise SupabaseError("Ingresa correo electrónico y contraseña.")
        res = self._auth_request(
            "POST",
            "token?grant_type=password",
            {"email": clean_email, "password": password},
        )
        if not res or not res.get("access_token"):
            raise SupabaseError("Credenciales inválidas o cuenta no confirmada.")
        self.access_token = res["access_token"]
        return res

    def refresh_auth(self, refresh_token):
        if not refresh_token:
            return None
        res = self._auth_request("POST", "token?grant_type=refresh_token", {"refresh_token": refresh_token})
        if res and res.get("access_token"):
            self.access_token = res["access_token"]
        return res

    def submit(self, fn, *args, **kwargs):
        """Ejecuta una llamada en segundo plano sin bloquear el hilo principal (60 FPS)."""
        if self._closed:
            return None
        if self._is_web:
            fut = _AsyncFuture()
            async_peer = None
            if getattr(fn, "__self__", None) is self and hasattr(fn, "__name__"):
                async_peer = getattr(self, f"{fn.__name__}_async", None)
            async def _runner():
                try:
                    if asyncio.iscoroutinefunction(fn):
                        fut.set_result(await fn(*args, **kwargs))
                    elif callable(async_peer):
                        fut.set_result(await async_peer(*args, **kwargs))
                    else:
                        fut.set_result(fn(*args, **kwargs))
                except Exception as ex:
                    fut.set_exception(ex)
            try:
                asyncio.ensure_future(_runner())
            except Exception as ex:
                fut.set_exception(ex)
            return fut
        return self._executor.submit(fn, *args, **kwargs)

    # ── Salas ──────────────────────────────────────────────────────────────
    def list_rooms(self):
        q = (
            "select=id,code,name,is_general,seed,elapsed,max_players,is_private,created_by,updated_at"
            "&order=is_general.desc,updated_at.desc&limit=30"
        )
        return self._request_sync("GET", "rooms", q) or []

    def get_general_room(self):
        q = (
            "select=id,code,name,is_general,seed,elapsed,max_players,is_private,created_by,updated_at"
            "&is_general=eq.true&limit=1"
        )
        rows = self._request_sync("GET", "rooms", q) or []
        return rows[0] if rows else None

    def create_room(self, name, seed, max_players=20, is_private=False, password="", created_by="player"):
        clean_name = (name or "Sala de Supervivencia").strip()[:32] or "Sala de Supervivencia"
        code = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        pw_hash = config.hash_room_password(password) if (is_private and password) else None
        row = {
            "code": code,
            "name": clean_name,
            "is_general": False,
            "seed": int(seed),
            "elapsed": 0.0,
            "max_players": max(2, min(50, int(max_players))),
            "is_private": bool(is_private or pw_hash),
            "password_hash": pw_hash,
            "created_by": str(created_by)[:24],
        }
        res = self._request_sync("POST", "rooms", body=row, prefer="return=representation")
        if not res:
            raise SupabaseError("No se pudo crear la sala.")
        room = res[0]
        room.pop("password_hash", None)
        return room

    def join_room_by_code(self, code, password=""):
        clean = urllib.parse.quote((code or "").strip().upper())
        if not clean:
            raise SupabaseError("Código de sala inválido.")
        q = (
            "select=id,code,name,is_general,seed,elapsed,max_players,is_private,password_hash,created_by,updated_at"
            f"&code=eq.{clean}&limit=1"
        )
        rows = self._request_sync("GET", "rooms", q) or []
        if not rows:
            raise SupabaseError("Sala no encontrada.")
        room = rows[0]
        expected_hash = room.pop("password_hash", None)
        if expected_hash and config.hash_room_password(password) != expected_hash:
            raise SupabaseError("Contraseña incorrecta.")
        return room

    def update_room_elapsed(self, room_id, elapsed):
        q = f"id=eq.{urllib.parse.quote(str(room_id))}"
        return self._request_sync(
            "PATCH",
            "rooms",
            q,
            body={"elapsed": float(elapsed), "updated_at": "now()"},
            prefer="return=minimal",
        )

    # ── Jugadores ──────────────────────────────────────────────────────────
    def check_nickname_available(self, room_id, player_id, nickname):
        """Verifica que no exista otro jugador en línea con el mismo apodo o ID en la sala."""
        rid = urllib.parse.quote(str(room_id))
        pid = urllib.parse.quote(str(player_id))
        nick = urllib.parse.quote((nickname or "").strip())
        if not nick:
            raise SupabaseError("Debes elegir un apodo válido.")
        rows = self._request_sync(
            "GET",
            "room_players",
            f"select=player_id,nickname&room_id=eq.{rid}&is_online=eq.true&nickname=ilike.{nick}&player_id=neq.{pid}&limit=1",
        ) or []
        if rows:
            raise SupabaseError(f"El apodo '{nickname}' ya está en uso en esta sala. Elige otro.")

    def upsert_player(self, room_id, player_state):
        payload = dict(player_state)
        payload["room_id"] = str(room_id)
        payload["is_online"] = True
        payload["last_seen"] = "now()"
        return self._request_sync(
            "POST",
            "room_players",
            query="on_conflict=room_id,player_id",
            body=payload,
            prefer="resolution=merge-duplicates,return=minimal",
        )

    def fetch_my_player(self, room_id, player_id):
        rid = urllib.parse.quote(str(room_id))
        pid = urllib.parse.quote(str(player_id))
        q = f"select=*&room_id=eq.{rid}&player_id=eq.{pid}&limit=1"
        rows = self._request_sync("GET", "room_players", q) or []
        return rows[0] if rows else None

    def fetch_online_players(self, room_id):
        rid = urllib.parse.quote(str(room_id))
        q = (
            "select=player_id,nickname,x,y,facing_x,facing_y,level_loc,hp,max_hp,"
            "held_item,swinging,dead,is_online,last_seen"
            f"&room_id=eq.{rid}&is_online=eq.true&order=last_seen.desc&limit=50"
        )
        return self._request_sync("GET", "room_players", q) or []

    def mark_player_offline(self, room_id, player_id):
        rid = urllib.parse.quote(str(room_id))
        pid = urllib.parse.quote(str(player_id))
        return self._request_sync(
            "PATCH",
            "room_players",
            f"room_id=eq.{rid}&player_id=eq.{pid}",
            body={"is_online": False},
            prefer="return=minimal",
        )

    # ── Mundo compartido (objetos, estructuras, nodos removidos) ───────────
    def fetch_world_level(self, room_id, level_loc="overworld"):
        rid = urllib.parse.quote(str(room_id))
        loc = urllib.parse.quote(str(level_loc))
        removed = self._request_sync(
            "GET", "room_removed_nodes", f"select=tx,ty&room_id=eq.{rid}&level_loc=eq.{loc}&limit=5000"
        ) or []
        structs = self._request_sync(
            "GET", "room_structures", f"select=tx,ty,kind,data&room_id=eq.{rid}&level_loc=eq.{loc}&limit=3000"
        ) or []
        drops = self._request_sync(
            "GET", "room_drops", f"select=id,item_id,count,dur,x,y&room_id=eq.{rid}&level_loc=eq.{loc}&limit=1000"
        ) or []
        return {"removed": removed, "structs": structs, "drops": drops}

    def push_removed_nodes(self, room_id, level_loc, tiles):
        if not tiles:
            return
        rows = [
            {"room_id": str(room_id), "level_loc": str(level_loc), "tx": int(tx), "ty": int(ty)}
            for tx, ty in tiles
        ]
        self._request_sync(
            "POST",
            "room_removed_nodes",
            query="on_conflict=room_id,level_loc,tx,ty",
            body=rows,
            prefer="resolution=ignore-duplicates,return=minimal",
        )

    def upsert_structures(self, room_id, level_loc, struct_dicts, updated_by=""):
        if not struct_dicts:
            return
        rows = []
        for s in struct_dicts:
            rows.append({
                "room_id": str(room_id),
                "level_loc": str(level_loc),
                "tx": int(s["tx"]),
                "ty": int(s["ty"]),
                "kind": str(s["k"]),
                "data": s,
                "updated_by": str(updated_by)[:24],
                "updated_at": "now()",
            })
        self._request_sync(
            "POST",
            "room_structures",
            query="on_conflict=room_id,level_loc,tx,ty",
            body=rows,
            prefer="resolution=merge-duplicates,return=minimal",
        )

    def delete_structure(self, room_id, level_loc, tx, ty):
        rid = urllib.parse.quote(str(room_id))
        loc = urllib.parse.quote(str(level_loc))
        self._request_sync(
            "DELETE",
            "room_structures",
            f"room_id=eq.{rid}&level_loc=eq.{loc}&tx=eq.{int(tx)}&ty=eq.{int(ty)}",
            prefer="return=minimal",
        )

    def create_drop(self, room_id, level_loc, item_id, count, dur, x, y):
        row = {
            "room_id": str(room_id),
            "level_loc": str(level_loc),
            "item_id": str(item_id),
            "count": max(1, int(count)),
            "dur": int(dur) if dur is not None else None,
            "x": float(x),
            "y": float(y),
        }
        res = self._request_sync("POST", "room_drops", body=row, prefer="return=representation")
        return res[0] if res else None

    def delete_drop(self, drop_id):
        if not drop_id:
            return
        did = urllib.parse.quote(str(drop_id))
        self._request_sync("DELETE", "room_drops", f"id=eq.{did}", prefer="return=minimal")

    # ── Chat por sala ──────────────────────────────────────────────────────
    def send_chat_message(self, room_id, player_id, nickname, message):
        clean = (message or "").strip()[:240]
        if not clean:
            return None
        row = {
            "room_id": str(room_id),
            "player_id": str(player_id),
            "nickname": str(nickname or "Jugador")[:18],
            "message": clean,
        }
        res = self._request_sync("POST", "room_messages", body=row, prefer="return=representation")
        return res[0] if res else None

    def fetch_chat_messages(self, room_id, limit=20):
        rid = urllib.parse.quote(str(room_id))
        q = (
            "select=id,player_id,nickname,message,created_at"
            f"&room_id=eq.{rid}&order=created_at.desc&limit={int(limit)}"
        )
        rows = self._request_sync("GET", "room_messages", q) or []
        rows.reverse()
        return rows

    # ── Grupos (Parties) y Misiones Compartidas ────────────────────────────
    def fetch_general_online_players(self):
        gen = self.get_general_room()
        if not gen:
            return []
        return self.fetch_online_players(gen["id"])

    def create_party(self, room_id, name, leader_id, nickname):
        clean = (name or "Grupo").strip()[:24] or "Grupo"
        code = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        res = self._request_sync(
            "POST",
            "room_parties",
            body={"room_id": str(room_id), "name": clean, "code": code, "leader_id": str(leader_id)},
            prefer="return=representation",
        )
        if not res:
            raise SupabaseError("No se pudo crear el grupo.")
        party = res[0]
        self._request_sync(
            "POST",
            "room_party_members",
            query="on_conflict=room_id,player_id",
            body={"party_id": party["id"], "room_id": str(room_id), "player_id": str(leader_id), "nickname": str(nickname)[:18]},
            prefer="resolution=merge-duplicates,return=minimal",
        )
        return party

    def join_party_by_code(self, room_id, code, player_id, nickname):
        rid = urllib.parse.quote(str(room_id))
        clean = urllib.parse.quote((code or "").strip().upper())
        if not clean:
            raise SupabaseError("Código de grupo inválido.")
        rows = self._request_sync("GET", "room_parties", f"select=*&room_id=eq.{rid}&code=eq.{clean}&limit=1") or []
        if not rows:
            raise SupabaseError("Grupo no encontrado en esta sala.")
        party = rows[0]
        self._request_sync(
            "POST",
            "room_party_members",
            query="on_conflict=room_id,player_id",
            body={"party_id": party["id"], "room_id": str(room_id), "player_id": str(player_id), "nickname": str(nickname)[:18]},
            prefer="resolution=merge-duplicates,return=minimal",
        )
        return party

    def leave_party(self, room_id, player_id):
        rid = urllib.parse.quote(str(room_id))
        pid = urllib.parse.quote(str(player_id))
        self._request_sync("DELETE", "room_party_members", f"room_id=eq.{rid}&player_id=eq.{pid}", prefer="return=minimal")

    def fetch_party_state(self, room_id, player_id):
        rid = urllib.parse.quote(str(room_id))
        parties = self._request_sync("GET", "room_parties", f"select=*&room_id=eq.{rid}&order=created_at.desc&limit=20") or []
        members = self._request_sync("GET", "room_party_members", f"select=*&room_id=eq.{rid}") or []
        my_mem = next((m for m in members if m.get("player_id") == player_id), None)
        my_party = next((p for p in parties if my_mem and p.get("id") == my_mem.get("party_id")), None)
        return {"parties": parties, "members": members, "my_party": my_party}

    def upsert_quest_progress(self, room_id, scope_key, quest_id, progress, status="active"):
        row = {
            "room_id": str(room_id),
            "scope_key": str(scope_key or "room"),
            "quest_id": str(quest_id),
            "progress": max(0, int(progress)),
            "status": "completed" if status == "completed" else "active",
            "updated_at": "now()",
        }
        self._request_sync(
            "POST",
            "room_quests",
            query="on_conflict=room_id,scope_key,quest_id",
            body=row,
            prefer="resolution=merge-duplicates,return=minimal",
        )

    def fetch_quests(self, room_id, scope_key="room"):
        rid = urllib.parse.quote(str(room_id))
        sc = urllib.parse.quote(str(scope_key or "room"))
        return self._request_sync("GET", "room_quests", f"select=quest_id,progress,status&room_id=eq.{rid}&scope_key=eq.{sc}") or []

    # ── Tradeo entre jugadores ─────────────────────────────────────────────
    def create_trade(self, room_id, from_pid, from_nick, to_pid, offer_item, offer_count, request_item, request_count):
        row = {
            "room_id": str(room_id),
            "from_player_id": str(from_pid),
            "from_nickname": str(from_nick)[:18],
            "to_player_id": str(to_pid),
            "offer_item": str(offer_item),
            "offer_count": max(1, int(offer_count)),
            "request_item": str(request_item),
            "request_count": max(1, int(request_count)),
            "status": "pending",
        }
        res = self._request_sync("POST", "room_trades", body=row, prefer="return=representation")
        return res[0] if res else None

    def fetch_my_trades(self, room_id, player_id):
        rid = urllib.parse.quote(str(room_id))
        pid = urllib.parse.quote(str(player_id))
        q = f"select=*&room_id=eq.{rid}&or=(to_player_id.eq.{pid},from_player_id.eq.{pid})&order=created_at.desc&limit=20"
        return self._request_sync("GET", "room_trades", q) or []

    def update_trade_status(self, trade_id, status):
        tid = urllib.parse.quote(str(trade_id))
        self._request_sync("PATCH", "room_trades", f"id=eq.{tid}", body={"status": status}, prefer="return=minimal")

    # ── Variantes 100% asíncronas para Web / Android APK ───────────────────
    async def list_rooms_async(self):
        q = (
            "select=id,code,name,is_general,seed,elapsed,max_players,is_private,created_by,updated_at"
            "&order=is_general.desc,updated_at.desc&limit=30"
        )
        return (await self._request_async("GET", "rooms", q)) or []

    async def get_general_room_async(self):
        q = (
            "select=id,code,name,is_general,seed,elapsed,max_players,is_private,created_by,updated_at"
            "&is_general=eq.true&limit=1"
        )
        rows = (await self._request_async("GET", "rooms", q)) or []
        return rows[0] if rows else None

    async def update_room_elapsed_async(self, room_id, elapsed):
        q = f"id=eq.{urllib.parse.quote(str(room_id))}"
        return await self._request_async(
            "PATCH", "rooms", query=q,
            body={"elapsed": round(float(elapsed), 2), "updated_at": "now()"},
            prefer="return=minimal",
        )

    async def upsert_player_async(self, room_id, player_state):
        payload = dict(player_state)
        payload["room_id"] = str(room_id)
        payload["is_online"] = True
        payload["last_seen"] = "now()"
        return await self._request_async(
            "POST", "room_players", query="on_conflict=room_id,player_id",
            body=payload, prefer="resolution=merge-duplicates,return=minimal",
        )

    async def fetch_online_players_async(self, room_id):
        rid = urllib.parse.quote(str(room_id))
        q = (
            "select=player_id,nickname,x,y,facing_x,facing_y,level_loc,hp,max_hp,"
            "held_item,swinging,dead,is_online,last_seen"
            f"&room_id=eq.{rid}&is_online=eq.true&order=last_seen.desc&limit=50"
        )
        return (await self._request_async("GET", "room_players", q)) or []

    async def fetch_general_online_players_async(self):
        gen = await self.get_general_room_async()
        if not gen:
            return []
        return await self.fetch_online_players_async(gen["id"])

    async def fetch_world_level_async(self, room_id, level_loc="overworld"):
        rid = urllib.parse.quote(str(room_id))
        loc = urllib.parse.quote(str(level_loc))
        removed = await self._request_async("GET", "room_removed_nodes", f"select=tx,ty&room_id=eq.{rid}&level_loc=eq.{loc}&limit=5000")
        structs = await self._request_async("GET", "room_structures", f"select=tx,ty,kind,data&room_id=eq.{rid}&level_loc=eq.{loc}&limit=3000")
        drops = await self._request_async("GET", "room_drops", f"select=id,item_id,count,dur,x,y&room_id=eq.{rid}&level_loc=eq.{loc}&limit=1000")
        return {"removed": removed or [], "structs": structs or [], "drops": drops or []}

    async def fetch_chat_messages_async(self, room_id, limit=20):
        rid = urllib.parse.quote(str(room_id))
        q = f"select=id,player_id,nickname,message,created_at&room_id=eq.{rid}&order=created_at.desc&limit={int(limit)}"
        rows = (await self._request_async("GET", "room_messages", q)) or []
        rows.reverse()
        return rows

    async def send_chat_message_async(self, room_id, player_id, nickname, message):
        clean = (message or "").strip()[:180]
        if not clean:
            return None
        row = {"room_id": str(room_id), "player_id": str(player_id), "nickname": str(nickname)[:18], "message": clean}
        res = await self._request_async("POST", "room_messages", body=row, prefer="return=representation")
        return res[0] if res else None

    async def fetch_party_state_async(self, room_id, player_id):
        rid = urllib.parse.quote(str(room_id))
        parties = await self._request_async("GET", "room_parties", f"select=*&room_id=eq.{rid}&order=created_at.desc&limit=20")
        members = await self._request_async("GET", "room_party_members", f"select=*&room_id=eq.{rid}")
        parties = parties or []
        members = members or []
        my_mem = next((m for m in members if m.get("player_id") == player_id), None)
        my_party = next((p for p in parties if my_mem and p.get("id") == my_mem.get("party_id")), None)
        return {"parties": parties, "members": members, "my_party": my_party}

    async def fetch_quests_async(self, room_id, scope_key="room"):
        rid = urllib.parse.quote(str(room_id))
        sc = urllib.parse.quote(str(scope_key or "room"))
        return (await self._request_async("GET", "room_quests", f"select=quest_id,progress,status&room_id=eq.{rid}&scope_key=eq.{sc}")) or []

    async def fetch_my_trades_async(self, room_id, player_id):
        rid = urllib.parse.quote(str(room_id))
        pid = urllib.parse.quote(str(player_id))
        q = f"select=*&room_id=eq.{rid}&or=(to_player_id.eq.{pid},from_player_id.eq.{pid})&order=created_at.desc&limit=20"
        return (await self._request_async("GET", "room_trades", q)) or []

    async def update_trade_status_async(self, trade_id, status):
        tid = urllib.parse.quote(str(trade_id))
        await self._request_async("PATCH", "room_trades", f"id=eq.{tid}", body={"status": status}, prefer="return=minimal")

    async def create_room_async(self, name, seed, max_players=20, is_private=False, password="", created_by="player"):
        clean_name = (name or "Sala de Supervivencia").strip()[:32] or "Sala de Supervivencia"
        code = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        pw_hash = config.hash_room_password(password) if (is_private and password) else None
        row = {
            "code": code,
            "name": clean_name,
            "is_general": False,
            "seed": int(seed),
            "elapsed": 0.0,
            "max_players": max(2, min(50, int(max_players))),
            "is_private": bool(is_private or pw_hash),
            "password_hash": pw_hash,
            "created_by": str(created_by)[:24],
        }
        res = await self._request_async("POST", "rooms", body=row, prefer="return=representation")
        if not res:
            raise SupabaseError("No se pudo crear la sala.")
        room = res[0]
        room.pop("password_hash", None)
        return room

    async def join_room_by_code_async(self, code, password=""):
        clean = urllib.parse.quote((code or "").strip().upper())
        if not clean:
            raise SupabaseError("Código de sala inválido.")
        q = (
            "select=id,code,name,is_general,seed,elapsed,max_players,is_private,password_hash,created_by,updated_at"
            f"&code=eq.{clean}&limit=1"
        )
        rows = (await self._request_async("GET", "rooms", q)) or []
        if not rows:
            raise SupabaseError("Sala no encontrada.")
        room = rows[0]
        expected_hash = room.pop("password_hash", None)
        if expected_hash and config.hash_room_password(password) != expected_hash:
            raise SupabaseError("Contraseña incorrecta.")
        return room
