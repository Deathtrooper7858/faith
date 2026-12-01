"""Descarga y empaqueta localmente el runtime WASM de Pygbag 0.9 en build/web/pygbag_cdn/
para que el APK de Capacitor pueda arrancar y jugarse 100% offline sin internet."""

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://pygame-web.github.io/archives/0.9/"
REPO_BASE_URL = "https://pygame-web.github.io/archives/repo/"
CORE_FILES = [
    "pythons.js",
    "cpythonrc.py",
    "browserfs.min.js",
    "empty.html",
    "empty.ogg",
    "cpython312/main.js",
    "cpython312/main.wasm",
    "cpython312/main.data",
]


def _download(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 0:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FaithOfSurviving-OfflineBundler/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        dest.write_bytes(data)
        print(f"Downloaded {url} -> {dest} ({len(data)} bytes)")
        return True
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            print(f"Warning: HTTP {exc.code} for {url}")
        return False
    except Exception as exc:
        print(f"Warning: could not fetch {url}: {exc}")
        return False


def bundle_offline(web_dir: str = "build/web") -> bool:
    cdn_dir = Path(web_dir) / "pygbag_cdn"
    ok = True
    for rel in CORE_FILES:
        if not _download(BASE_URL + rel, cdn_dir / rel):
            ok = False

    # Patch cpythonrc.py so package index URLs point to local ./pygbag_cdn/repo/
    rc_file = cdn_dir / "cpythonrc.py"
    if rc_file.exists():
        rc_txt = rc_file.read_text(encoding="utf-8", errors="ignore")
        rc_txt = rc_txt.replace("https://pygame-web.github.io/archives/repo/", "./pygbag_cdn/repo/")
        rc_txt = rc_txt.replace("https://pygame-web.github.io/archives/0.9/", "./pygbag_cdn/")
        rc_file.write_text(rc_txt, encoding="utf-8")

    # Cache repo index and required wheels (pygame, numpy, pillow) from /archives/repo/
    for idx_name in ("index-090-cp312.json", "repodata.json"):
        idx_dest = cdn_dir / "repo" / idx_name
        if _download(REPO_BASE_URL + idx_name, idx_dest):
            try:
                data = json.loads(idx_dest.read_text(encoding="utf-8"))
                raw_txt = json.dumps(data)
                for whl in set(re.findall(r'[a-zA-Z0-9_./-]+\.whl', raw_txt)):
                    name_low = whl.lower()
                    if any(pkg in name_low for pkg in ("pygame_ce", "pygame-ce", "numpy", "pillow")):
                        whl_rel = whl.lstrip("/")
                        if whl_rel.startswith("repo/"):
                            whl_rel = whl_rel[5:]
                        _download(REPO_BASE_URL + whl_rel, cdn_dir / "repo" / whl_rel)
            except Exception as exc:
                print(f"Warning: could not parse {idx_name}: {exc}")

    return ok


if __name__ == "__main__":
    import sys
    target = sys.argv[1] if len(sys.argv) > 1 else "build/web"
    success = bundle_offline(target)
    raise SystemExit(0 if success else 1)
