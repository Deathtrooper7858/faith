"""
Script to patch Pygbag's generated web assets for robust Android WebView execution.
Fixes:
1. Ensures both faith.apk and faith-of-surviving.apk exist so no 404 occurs.
2. Direct extraction of {bundle}.apk using zipfile.
3. Automatically sets MM.UME = True so it never blocks waiting for a touch.
4. Removes .tar and .tar.gz so Android Gradle asset merger never fails on duplicate resources.
5. Sets autorun: 1, ume_block: 0, gui_divider: 1, xtermjs: 0, gui_debug: 0.
"""

import os
import re
import shutil
from pathlib import Path

def patch_web(web_dir="build/web", offline=False):
    web_path = Path(web_dir)
    index_file = web_path / "index.html"
    if not index_file.exists():
        print(f"Error: {index_file} not found")
        return False

    with open(index_file, "r", encoding="utf-8") as f:
        content = f.read()

    # 0. Fix broken Pygbag 0.9.3 CDN URL (browserfs.min.js 404 & localhost:8000 fallback) -> use archives/0.9/ (or local ./pygbag_cdn/)
    content = content.replace("https://pygame-web.github.io/cdn/0.9.3//", "https://pygame-web.github.io/archives/0.9/")
    content = content.replace("https://pygame-web.github.io/cdn/0.9.3/", "https://pygame-web.github.io/archives/0.9/")
    content = content.replace('href="favicon.png"', 'href="favicon.png?v=3"')
    content = re.sub(r'\s*<meta\s+name=["\']viewport["\'][^>]*>', '', content, flags=re.IGNORECASE)
    content = re.sub(r"<title>.*?</title>", "<title>Faith of Surviving</title>", content, flags=re.DOTALL)

    # 1. Patch config block
    content = re.sub(r'xtermjs\s*:\s*["\']1["\']', 'xtermjs : "0"', content)
    content = re.sub(r'gui_divider\s*:\s*2', 'gui_divider : 1', content)
    content = re.sub(r'ume_block\s*:\s*1', 'ume_block : 0', content)
    content = re.sub(r'autorun\s*:\s*0', 'autorun : 1', content)
    content = re.sub(r'gui_debug\s*:\s*2', 'gui_debug : 0', content)
    content = re.sub(r'user_canvas_managed\s*:\s*\d+', 'user_canvas_managed : 0', content)

    # 2. Patch background and archive extraction in python custom_site()
    content = content.replace('platform.document.body.style.background = "#7f7f7f"', 'platform.document.body.style.background = "#000000"')
    content = content.replace('platform.document.body.style.background = "#0c0d14"', 'platform.document.body.style.background = "#000000"')

    old_unpack_pattern = r"# unpack filesystem from compressed archive into work dir.*?platform\.run_main"
    new_unpack_code = '''# unpack filesystem from compressed archive into work dir
    import zipfile
    archive_name = f"{bundle}.apk"
    print(f"Opening archive: {archive_name}")
    async with platform.fopen(archive_name, "rb") as archive:
        with zipfile.ZipFile(archive) as zip_ref:
            zip_ref.extractall(appdir.as_posix())
    print(f"Successfully extracted {archive_name}")

    platform.run_main'''

    content = re.sub(old_unpack_pattern, new_unpack_code, content, flags=re.DOTALL)

    # 3. Prevent UME blocking loop by forcing MM.UME = True
    content = content.replace("if not platform.window.MM.UME:", "platform.window.MM.UME = True\n    if False:")

    # 4. Add black background styling, error interceptor and auto-touch audio engagement script before </head>
    touch_helper = '''
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover" />
    <meta name="apple-mobile-web-app-capable" content="yes" />
    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
    <meta name="apple-mobile-web-app-title" content="Faith of Surviving" />
    <link rel="apple-touch-icon" href="favicon.png" />
    <style>
    html, body, canvas {
        width: 100% !important;
        height: 100% !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
        background-color: #000000 !important;
        touch-action: none !important;
        user-select: none !important;
        -webkit-user-select: none !important;
        -webkit-touch-callout: none !important;
        overscroll-behavior: none !important;
    }
    #infobox {
        display: none !important;
    }
    </style>
    <script>
    window.addEventListener("error", function (e) {
        console.error("Intercepted Web Error:", e.message, e.filename, e.lineno);
        if (e.error && e.error.stack) { console.error(e.error.stack); }
        e.stopImmediatePropagation();
        e.preventDefault();
        return true;
    }, true);
    window.addEventListener("unhandledrejection", function (e) {
        console.error("Intercepted Promise Rejection:", e.reason);
        e.stopImmediatePropagation();
        e.preventDefault();
        return true;
    }, true);
    window.IS_FAITH_APK = (/Android|iPhone|iPad|iPod|FaithAPK/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && /Macintosh/i.test(navigator.userAgent)) || (window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform()));
    window.IS_FAITH_MOBILE = window.IS_FAITH_APK || (!!(window.matchMedia && window.matchMedia("(pointer: coarse)").matches) && (navigator.maxTouchPoints || 0) > 0);
    window.__faithFsBtnActive = false;
    window.__faithFsHandledAt = 0;
    window.__faithIsFullscreen = function() {
        return !!(document.fullscreenElement || document.webkitFullscreenElement);
    };
    window.__faithToggleFullscreen = function() {
        try {
            if (window.__faithIsFullscreen()) {
                var exitFn = document.exitFullscreen || document.webkitExitFullscreen;
                if (exitFn) {
                    var p = exitFn.call(document);
                    if (p && p.catch) p.catch(function(){});
                }
                return false;
            } else {
                var el = document.documentElement || document.getElementById("canvas") || document.body;
                var reqFn = el && (el.requestFullscreen || el.webkitRequestFullscreen);
                if (reqFn) {
                    var p2 = reqFn.call(el);
                    if (p2 && p2.catch) p2.catch(function(){});
                }
                return true;
            }
        } catch (err) {
            return false;
        }
    };
    (function() {
        function handleFsGesture(ev) {
            if (!window.__faithFsBtnActive) return;
            var cv = document.getElementById("canvas");
            if (!cv) return;
            var r = cv.getBoundingClientRect();
            if (!r || r.width <= 0 || r.height <= 0) return;
            var pt = (ev.changedTouches && ev.changedTouches[0]) || ev;
            if (typeof pt.clientX !== "number") return;
            var scale = Math.min(r.width / 1280, r.height / 720);
            var dw = 1280 * scale, dh = 720 * scale;
            var ox = r.left + (r.width - dw) / 2, oy = r.top + (r.height - dh) / 2;
            var gx = (pt.clientX - ox) / scale, gy = (pt.clientY - oy) / scale;
            // Botón Pant. Comp en OptionsControlsOverlay: x=886, y=127, w=166, h=44
            if (gx >= 886 && gx <= 1052 && gy >= 127 && gy <= 171) {
                if (Date.now() - window.__faithFsHandledAt > 350) {
                    window.__faithFsHandledAt = Date.now();
                    window.__faithToggleFullscreen();
                }
            }
        }
        window.addEventListener("pointerup", handleFsGesture, true);
        window.addEventListener("touchend", handleFsGesture, true);
        window.addEventListener("click", handleFsGesture, true);
    })();
    window.addEventListener("gamepadconnected", function() {});
    window.__faithHttpMap = {};
    window.__faithHttpSeq = 1;
    window.__faithHttpStart = function(method, url, headersJson, bodyStr) {
        var id = window.__faithHttpSeq++;
        var slot = {done: false, status: 0, text: "", err: ""};
        window.__faithHttpMap[id] = slot;
        try {
            var opts = {method: method, headers: JSON.parse(headersJson || "{}")};
            if (bodyStr !== null && bodyStr !== undefined && bodyStr !== "" && method !== "GET" && method !== "HEAD") {
                opts.body = bodyStr;
            }
            fetch(url, opts).then(function(resp) {
                slot.status = resp.status;
                return resp.text();
            }).then(function(txt) {
                slot.text = txt || "";
                slot.done = true;
            }).catch(function(e) {
                slot.err = String(e || "Network error");
                slot.done = true;
            });
        } catch (err) {
            slot.err = String(err || "Fetch init error");
            slot.done = true;
        }
        return id;
    };
    window.__faithHttpPoll = function(id) {
        var slot = window.__faithHttpMap[id];
        if (!slot) return JSON.stringify({done: true, status: 0, text: "", err: "missing"});
        if (!slot.done) return "";
        delete window.__faithHttpMap[id];
        return JSON.stringify(slot);
    };
    window.__faithRt = {ws: null, topic: "", inbox: [], evInbox: [], hb: null, recTimer: null, ref: 1, open: false, joined: false, manualClose: false, wsUrl: "", token: ""};
    window.__faithRtConnect = function(wsUrl, topic, accessToken) {
        try {
            window.__faithRtClose();
            var rt = window.__faithRt;
            rt.manualClose = false;
            rt.wsUrl = wsUrl;
            rt.topic = topic;
            rt.token = accessToken || "";
            rt.inbox = [];
            rt.evInbox = [];
            rt.open = false;
            rt.joined = false;
            var openSock = function(useToken) {
                if (rt.manualClose) return;
                var ws = new WebSocket(rt.wsUrl);
                rt.ws = ws;
                var sentToken = !!(useToken && rt.token);
                ws.onopen = function() {
                    rt.open = true;
                    var pl = {config: {broadcast: {self: false, ack: false}}};
                    if (sentToken) pl.access_token = rt.token;
                    ws.send(JSON.stringify({
                        topic: rt.topic,
                        event: "phx_join",
                        payload: pl,
                        ref: String(rt.ref++)
                    }));
                    if (rt.hb) clearInterval(rt.hb);
                    rt.hb = setInterval(function() {
                        if (ws.readyState === 1) {
                            ws.send(JSON.stringify({topic: "phoenix", event: "heartbeat", payload: {}, ref: String(rt.ref++)}));
                        }
                    }, 25000);
                };
                ws.onmessage = function(ev) {
                    try {
                        var msg = JSON.parse(ev.data);
                        if (msg && msg.event === "phx_reply" && msg.topic === rt.topic && msg.payload) {
                            if (msg.payload.status === "ok") {
                                rt.joined = true;
                            } else if (sentToken) {
                                sentToken = false;
                                ws.send(JSON.stringify({
                                    topic: rt.topic,
                                    event: "phx_join",
                                    payload: {config: {broadcast: {self: false, ack: false}}},
                                    ref: String(rt.ref++)
                                }));
                            }
                        } else if (msg && msg.event === "broadcast" && msg.payload && msg.payload.payload) {
                            var bev = msg.payload.event;
                            if (bev === "pos") {
                                rt.inbox.push(msg.payload.payload);
                                if (rt.inbox.length > 120) rt.inbox.shift();
                            } else if (bev) {
                                rt.evInbox.push({ev: bev, data: msg.payload.payload});
                                if (rt.evInbox.length > 120) rt.evInbox.shift();
                            }
                        }
                    } catch (e) {}
                };
                ws.onclose = function() {
                    rt.open = false;
                    rt.joined = false;
                    if (rt.hb) { clearInterval(rt.hb); rt.hb = null; }
                    if (!rt.manualClose && !rt.recTimer) {
                        rt.recTimer = setTimeout(function() {
                            rt.recTimer = null;
                            openSock(true);
                        }, 2000);
                    }
                };
                ws.onerror = function() { rt.open = false; rt.joined = false; };
            };
            openSock(true);
        } catch (err) {}
    };
    window.__faithRtJoined = function() { return !!(window.__faithRt && window.__faithRt.joined); };
    window.__faithRtSend = function(payloadJson) {
        return window.__faithRtSendEvent("pos", payloadJson);
    };
    window.__faithRtSendEvent = function(evName, payloadJson) {
        var rt = window.__faithRt;
        if (!rt.ws || rt.ws.readyState !== 1 || !rt.joined) return false;
        try {
            rt.ws.send(JSON.stringify({
                topic: rt.topic,
                event: "broadcast",
                payload: {type: "broadcast", event: evName, payload: JSON.parse(payloadJson)},
                ref: String(rt.ref++)
            }));
            return true;
        } catch (e) { return false; }
    };
    window.__faithRtDrain = function() {
        var rt = window.__faithRt;
        if (!rt.inbox.length) return "[]";
        var out = JSON.stringify(rt.inbox);
        rt.inbox = [];
        return out;
    };
    window.__faithRtDrainEvents = function() {
        var rt = window.__faithRt;
        if (!rt.evInbox.length) return "[]";
        var out = JSON.stringify(rt.evInbox);
        rt.evInbox = [];
        return out;
    };
    window.__faithRtClose = function() {
        var rt = window.__faithRt;
        rt.manualClose = true;
        if (rt.recTimer) { clearTimeout(rt.recTimer); rt.recTimer = null; }
        if (rt.hb) { clearInterval(rt.hb); rt.hb = null; }
        if (rt.ws) { try { rt.ws.close(); } catch (e) {} rt.ws = null; }
        rt.open = false;
        rt.joined = false;
        rt.inbox = [];
        rt.evInbox = [];
    };
    window.__faithGetGamepads = function() {
        try {
            var nat = "";
            if (window.FaithNativeGamepad && window.FaithNativeGamepad.getStateJson) {
                nat = window.FaithNativeGamepad.getStateJson() || "";
            }
            var out = [];
            if (navigator.getGamepads) {
                var pads = navigator.getGamepads();
                for (var i = 0; i < pads.length; i++) {
                    var p = pads[i];
                    if (!p || !p.connected) continue;
                    var btns = [];
                    for (var b = 0; b < p.buttons.length; b++) {
                        btns.push(p.buttons[b] ? (p.buttons[b].pressed ? 1 : (p.buttons[b].value > 0.45 ? 1 : 0)) : 0);
                    }
                    while (btns.length < 16) btns.push(0);
                    var axes = [];
                    for (var a = 0; a < p.axes.length; a++) {
                        axes.push(Number(p.axes[a].toFixed(3)));
                    }
                    if (p.mapping !== "standard" && axes.length >= 10) {
                        var hat = axes[9];
                        if (hat >= -1.05 && hat <= 1.05) {
                            if (Math.abs(hat - (-1.0)) < 0.12) btns[12] = 1;
                            else if (Math.abs(hat - (-0.714)) < 0.12) { btns[12] = 1; btns[15] = 1; }
                            else if (Math.abs(hat - (-0.428)) < 0.12) btns[15] = 1;
                            else if (Math.abs(hat - (-0.142)) < 0.12) { btns[13] = 1; btns[15] = 1; }
                            else if (Math.abs(hat - (0.142)) < 0.12) btns[13] = 1;
                            else if (Math.abs(hat - (0.428)) < 0.12) { btns[13] = 1; btns[14] = 1; }
                            else if (Math.abs(hat - (0.714)) < 0.12) btns[14] = 1;
                            else if (Math.abs(hat - (1.0)) < 0.12) { btns[12] = 1; btns[14] = 1; }
                        }
                    }
                    out.push({index: p.index, id: p.id || "Gamepad", axes: axes, buttons: btns});
                }
            }
            if (nat && nat !== "[]") {
                if (out.length > 0) {
                    try {
                        var np = JSON.parse(nat);
                        var hasInput = np[0] && (np[0].buttons.some(function(v){return v;}) || np[0].axes.some(function(v){return Math.abs(v) > 0.15;}));
                        if (!hasInput) return JSON.stringify(out);
                    } catch (e2) {}
                }
                return nat;
            }
            return out.length ? JSON.stringify(out) : "[]";
        } catch (err) {
            return "[]";
        }
    };
    (function() {
        function unlock() {
            if (window.MM) { window.MM.UME = true; }
        }
        window.addEventListener("touchstart", unlock, { passive: true });
        window.addEventListener("pointerdown", unlock, { passive: true });
        window.addEventListener("click", unlock, { passive: true });
        unlock();
    })();
    </script>
</head>'''
    if "</head>" in content and "background-color: #000000" not in content:
        content = content.replace("</head>", touch_helper)

    if offline or (web_path / "pygbag_cdn" / "pythons.js").exists():
        content = content.replace("https://pygame-web.github.io/archives/0.9/", "./pygbag_cdn/")
        content = content.replace("https://pygame-web.github.io/archives/repo/", "./pygbag_cdn/repo/")
        print("Configured local offline Pygbag CDN (./pygbag_cdn/)")

    with open(index_file, "w", encoding="utf-8") as f:
        f.write(content)

    # 4b. Replace default Pygbag favicon.png with the official game icon (assets/icon.png)
    icon_src = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
    favicon_dst = web_path / "favicon.png"
    if icon_src.exists():
        shutil.copy2(icon_src, favicon_dst)
        print(f"Updated {favicon_dst} with official game icon")

    print(f"Successfully patched {index_file}")

    # 5. Ensure both faith.apk and faith-of-surviving.apk exist and are identical
    apk1 = web_path / "faith.apk"
    apk2 = web_path / "faith-of-surviving.apk"
    if apk2.exists():
        shutil.copy2(apk2, apk1)
        print(f"Synced {apk2.name} -> {apk1.name}")
    elif apk1.exists():
        shutil.copy2(apk1, apk2)
        print(f"Synced {apk1.name} -> {apk2.name}")

    # 6. Remove .tar and .tar.gz so Android Gradle asset merger doesn't encounter duplicate resource collisions
    for f in list(web_path.glob("*.tar")) + list(web_path.glob("*.tar.gz")):
        try:
            f.unlink()
            print(f"Removed redundant archive {f.name} to prevent AAPT merger collision")
        except Exception as e:
            print(f"Could not remove {f.name}: {e}")

    return True

if __name__ == "__main__":
    import sys
    patch_web(offline=("--offline" in sys.argv))
