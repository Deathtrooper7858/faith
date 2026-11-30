"""Genera los iconos oficiales de Faith of Surviving para escritorio (.png/.ico) y Android (mipmaps)."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
RES = ROOT / "android" / "app" / "src" / "main" / "res"

MIPMAPS = {
    "mipmap-mdpi": (48, 108),
    "mipmap-hdpi": (72, 162),
    "mipmap-xhdpi": (96, 216),
    "mipmap-xxhdpi": (144, 324),
    "mipmap-xxxhdpi": (192, 432),
}


def draw_icon(size=512, round_mask=False, foreground_only=False):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 512.0

    if not foreground_only:
        # Fondo oscuro con borde dorado
        pad = int(16 * s)
        if round_mask:
            d.ellipse([pad, pad, size - pad, size - pad], fill=(16, 20, 34, 255), outline=(245, 198, 72, 255), width=max(2, int(18 * s)))
            d.ellipse([int(38 * s), int(38 * s), size - int(38 * s), size - int(38 * s)], fill=(24, 30, 50, 255))
        else:
            rad = int(96 * s)
            d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=rad, fill=(16, 20, 34, 255), outline=(245, 198, 72, 255), width=max(2, int(18 * s)))
            d.rounded_rectangle([int(38 * s), int(38 * s), size - int(38 * s), size - int(38 * s)], radius=int(78 * s), fill=(24, 30, 50, 255))

    # Brillo cálido detrás de la fogata
    cx, cy = int(256 * s), int(272 * s)
    for r, col in [(140, (255, 140, 40, 40)), (105, (255, 175, 55, 70)), (70, (255, 210, 90, 95))]:
        rr = int(r * s)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)

    # Troncos cruzados de la fogata
    d.polygon([
        (int(142 * s), int(365 * s)), (int(366 * s), int(325 * s)),
        (int(374 * s), int(356 * s)), (int(150 * s), int(396 * s)),
    ], fill=(122, 74, 42, 255), outline=(72, 42, 22, 255))
    d.polygon([
        (int(148 * s), int(326 * s)), (int(372 * s), int(366 * s)),
        (int(364 * s), int(396 * s)), (int(140 * s), int(356 * s)),
    ], fill=(146, 90, 52, 255), outline=(78, 46, 24, 255))

    # Llama exterior (naranja/dorado)
    d.polygon([
        (int(256 * s), int(112 * s)),
        (int(316 * s), int(196 * s)),
        (int(336 * s), int(272 * s)),
        (int(298 * s), int(336 * s)),
        (int(214 * s), int(336 * s)),
        (int(176 * s), int(272 * s)),
        (int(198 * s), int(198 * s)),
    ], fill=(248, 128, 36, 255))

    # Llama media (dorado brillante)
    d.polygon([
        (int(256 * s), int(152 * s)),
        (int(298 * s), int(222 * s)),
        (int(306 * s), int(286 * s)),
        (int(278 * s), int(332 * s)),
        (int(234 * s), int(332 * s)),
        (int(206 * s), int(286 * s)),
        (int(214 * s), int(222 * s)),
    ], fill=(255, 206, 72, 255))

    # Núcleo blanco-amarillo
    d.polygon([
        (int(256 * s), int(218 * s)),
        (int(280 * s), int(276 * s)),
        (int(268 * s), int(324 * s)),
        (int(244 * s), int(324 * s)),
        (int(232 * s), int(276 * s)),
    ], fill=(255, 248, 205, 255))

    # Chispas superiores
    for px, py, pr in [(192, 148, 9), (324, 138, 8), (256, 86, 7)]:
        rr = max(2, int(pr * s))
        d.ellipse([int(px * s) - rr, int(py * s) - rr, int(px * s) + rr, int(py * s) + rr], fill=(255, 226, 120, 230))

    return img


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    icon_512 = draw_icon(512, round_mask=False, foreground_only=False)
    icon_512.save(ASSETS / "icon.png", format="PNG")
    icon_512.save(
        ASSETS / "icon.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Saved {ASSETS / 'icon.png'} and {ASSETS / 'icon.ico'}")

    if RES.exists():
        for folder, (launcher_px, fg_px) in MIPMAPS.items():
            out_dir = RES / folder
            out_dir.mkdir(parents=True, exist_ok=True)
            draw_icon(launcher_px, round_mask=False).save(out_dir / "ic_launcher.png", format="PNG")
            draw_icon(launcher_px, round_mask=True).save(out_dir / "ic_launcher_round.png", format="PNG")
            draw_icon(fg_px, foreground_only=True).save(out_dir / "ic_launcher_foreground.png", format="PNG")
            print(f"Updated Android icons in {out_dir}")


if __name__ == "__main__":
    main()
