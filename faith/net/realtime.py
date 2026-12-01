"""Cliente WebSocket ligero (Supabase Realtime Broadcast) para Web/APK y Escritorio."""
import base64
import hashlib
import json
import os
import queue
import struct
import sys
import threading
import time
import urllib.parse

try:
    import socket
    import ssl
except Exception:
    socket = None
    ssl = None


class RealtimeClient:
    """Conecta a Supabase Realtime Broadcast (wss://.../realtime/v1/websocket) sin dependencias externas."""

    def __init__(self, base_url, api_key, room_id, access_token=""):
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.access_token = access_token or ""
        self.room_id = str(room_id)
        self.topic = f"realtime:room_{self.room_id}"
        self._is_web = (sys.platform == "emscripten" or "pygbag" in sys.modules)
        self._closed = False
        self._inbox = queue.Queue(maxsize=150)
        self._ev_inbox = queue.Queue(maxsize=150)
        self._outbox = queue.Queue(maxsize=96)
        self._thread = None
        self.connected = False
        self.joined = False

        if not self.base_url or not self.api_key:
            return
        parsed = urllib.parse.urlparse(self.base_url)
        ws_scheme = "wss" if parsed.scheme == "https" else "ws"
        self.ws_url = f"{ws_scheme}://{parsed.netloc}/realtime/v1/websocket?apikey={urllib.parse.quote(self.api_key)}&vsn=1.0.0"

        if self._is_web:
            self._connect_web()
        else:
            self._thread = threading.Thread(target=self._desktop_loop, daemon=True)
            self._thread.start()

    def _connect_web(self):
        try:
            import platform
            win = getattr(platform, "window", None)
            if win:
                win.eval(
                    f"window.__faithRtConnect && window.__faithRtConnect({json.dumps(self.ws_url)}, "
                    f"{json.dumps(self.topic)}, {json.dumps(self.access_token)})"
                )
                self.connected = True
        except Exception:
            pass

    def is_joined(self):
        if self._closed:
            return False
        if self._is_web:
            try:
                import platform
                win = getattr(platform, "window", None)
                if win:
                    return bool(win.eval("Boolean(window.__faithRtJoined && window.__faithRtJoined())"))
            except Exception:
                return False
        return self.joined

    def send_pos(self, payload_dict):
        self.send_event("pos", payload_dict)

    def send_event(self, ev_name, payload_dict):
        if self._closed:
            return
        raw = json.dumps(payload_dict, separators=(",", ":"))
        if self._is_web:
            try:
                import platform
                win = getattr(platform, "window", None)
                if win:
                    win.eval(f"window.__faithRtSendEvent && window.__faithRtSendEvent({json.dumps(ev_name)}, {json.dumps(raw)})")
            except Exception:
                pass
        else:
            try:
                if self._outbox.full():
                    self._outbox.get_nowait()
                self._outbox.put_nowait((ev_name, payload_dict))
            except Exception:
                pass

    def drain_events(self):
        """Devuelve eventos broadcast distintos de 'pos': [{'ev': ..., 'data': ...}]."""
        if self._closed:
            return []
        if self._is_web:
            try:
                import platform
                win = getattr(platform, "window", None)
                if win:
                    raw = win.eval("window.__faithRtDrainEvents ? window.__faithRtDrainEvents() : '[]'")
                    s = str(raw or "[]")
                    if s and s != "[]":
                        return json.loads(s)
            except Exception:
                pass
            return []
        out = []
        while not self._ev_inbox.empty():
            try:
                out.append(self._ev_inbox.get_nowait())
            except queue.Empty:
                break
        return out

    def drain(self):
        """Devuelve la lista de paquetes de posición recibidos desde el último frame."""
        if self._closed:
            return []
        if self._is_web:
            try:
                import platform
                win = getattr(platform, "window", None)
                if win:
                    raw = win.eval("window.__faithRtDrain ? window.__faithRtDrain() : '[]'")
                    s = str(raw or "[]")
                    if s and s != "[]":
                        return json.loads(s)
            except Exception:
                pass
            return []
        out = []
        while not self._inbox.empty():
            try:
                out.append(self._inbox.get_nowait())
            except queue.Empty:
                break
        return out

    def close(self):
        self._closed = True
        self.connected = False
        if self._is_web:
            try:
                import platform
                win = getattr(platform, "window", None)
                if win:
                    win.eval("window.__faithRtClose && window.__faithRtClose()")
            except Exception:
                pass

    # ── Cliente RFC-6455 ligero para Windows / Escritorio ───────────────────
    def _send_frame(self, sock, text):
        data = text.encode("utf-8")
        mask = os.urandom(4)
        header = bytearray([0x81])
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        sock.sendall(bytes(header) + masked)

    def _recv_exact(self, sock, n):
        buf = bytearray()
        while len(buf) < n and not self._closed:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("EOF")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_frame(self, sock):
        b1, b2 = self._recv_exact(sock, 2)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(sock, 2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(sock, 8))[0]
        mask = self._recv_exact(sock, 4) if masked else b""
        payload = self._recv_exact(sock, length) if length else b""
        if masked:
            payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        return opcode, payload

    def _desktop_loop(self):
        if socket is None:
            return
        parsed = urllib.parse.urlparse(self.ws_url)
        host = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        ref = 1
        while not self._closed:
            sock = None
            try:
                raw_sock = socket.create_connection((host, port), timeout=10)
                if parsed.scheme == "wss":
                    if ssl is None:
                        return
                    ctx = ssl.create_default_context()
                    sock = ctx.wrap_socket(raw_sock, server_hostname=host)
                else:
                    sock = raw_sock
                ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
                req = (
                    f"GET {path} HTTP/1.1\r\n"
                    f"Host: {host}\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Key: {ws_key}\r\n"
                    "Sec-WebSocket-Version: 13\r\n\r\n"
                )
                sock.sendall(req.encode("ascii"))
                resp = b""
                while b"\r\n\r\n" not in resp:
                    c = sock.recv(1024)
                    if not c:
                        raise ConnectionError("Handshake EOF")
                    resp += c
                if b"101 " not in resp.split(b"\r\n", 1)[0]:
                    raise ConnectionError("WS upgrade failed")

                self.connected = True
                join_pl = {"config": {"broadcast": {"self": False, "ack": False}}}
                if self.access_token:
                    join_pl["access_token"] = self.access_token
                self._send_frame(sock, json.dumps({
                    "topic": self.topic,
                    "event": "phx_join",
                    "payload": join_pl,
                    "ref": str(ref),
                }))
                ref += 1
                sock.settimeout(0.02)
                last_hb = time.time()

                while not self._closed:
                    # 1. Enviar mensajes pendientes
                    while not self._outbox.empty():
                        ev_name, p = self._outbox.get_nowait()
                        self._send_frame(sock, json.dumps({
                            "topic": self.topic,
                            "event": "broadcast",
                            "payload": {"type": "broadcast", "event": ev_name, "payload": p},
                            "ref": str(ref),
                        }))
                        ref += 1
                    # 2. Heartbeat cada 25s
                    now = time.time()
                    if now - last_hb >= 25.0:
                        last_hb = now
                        self._send_frame(sock, json.dumps({
                            "topic": "phoenix", "event": "heartbeat", "payload": {}, "ref": str(ref)
                        }))
                        ref += 1
                    # 3. Leer mensajes entrantes
                    try:
                        op, data = self._recv_frame(sock)
                        if op == 8:
                            break
                        if op == 9:  # ping -> pong
                            continue
                        if op == 1 and data:
                            msg = json.loads(data.decode("utf-8", errors="replace"))
                            ev = msg.get("event")
                            if ev == "phx_reply" and msg.get("topic") == self.topic and (msg.get("payload") or {}).get("status") == "ok":
                                self.joined = True
                            elif ev == "broadcast":
                                pl = (msg.get("payload") or {})
                                bev = pl.get("event")
                                bdata = pl.get("payload")
                                if bev == "pos" and isinstance(bdata, dict):
                                    if self._inbox.full():
                                        self._inbox.get_nowait()
                                    self._inbox.put_nowait(bdata)
                                elif bev and bdata is not None:
                                    if self._ev_inbox.full():
                                        self._ev_inbox.get_nowait()
                                    self._ev_inbox.put_nowait({"ev": bev, "data": bdata})
                    except (socket.timeout, ssl.SSLWantReadError):
                        pass
            except Exception:
                self.connected = False
            finally:
                self.connected = False
                if sock:
                    try:
                        sock.close()
                    except Exception:
                        pass
            if not self._closed:
                time.sleep(2.0)
