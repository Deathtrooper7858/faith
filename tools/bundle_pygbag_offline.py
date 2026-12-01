"""Descarga y empaqueta localmente el runtime WASM de Pygbag 0.9 en build/web/pygbag_cdn/
para que el APK de Capacitor pueda arrancar y jugarse 100% offline sin internet."""

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://pygame-web.github.io/archives/0.9/"
CORE_FILES = [
    "pythons.js",
    "browserfs.min.js",
    "empty.html",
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

    # Check if repodata.json exists for cp312 packages and cache pygame/numpy/pillow wheels if listed
    for idx_rel in ("repo/index-090-cp312.json", "repo/repodata.json", "cpython312/repodata.json"):
        idx_dest = cdn_dir / idx_rel
        if _download(BASE_URL + idx_rel, idx_dest):
            try:
                data = json.loads(idx_dest.read_text(encoding="utf-8"))
                raw_txt = json.dumps(data)
                for whl in set(re.findall(r'[a-zA-Z0-9_./-]+\.whl', raw_txt)):
                    if any(pkg in whl.lower() for pkg in ("pygame", "numpy", "pillow")):
                        whl_rel = whl.lstrip("/")
                        if not whl_rel.startswith("repo/"):
                            whl_rel = "repo/" + whl_rel
                        _download(BASE_URL + whl_rel, cdn_dir / whl_rel)
            except Exception as exc:
                print(f"Warning: could not parse {idx_rel}: {exc}")

    return ok


if __name__ == "__main__":
    import sys
    target = sys.argv[1] if len(sys.argv) > 1 else "build/web"
    success = bundle_offline(target)
    raise SystemExit(0 if success else 1)
