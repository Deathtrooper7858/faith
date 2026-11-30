"""Genera assets PNG 64x64 para los nuevos objetos del juego."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "images" / "objects"


def make_gem():
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(32, 6), (52, 22), (46, 54), (18, 54), (12, 22)], fill=(38, 196, 224, 255), outline=(14, 58, 86, 255))
    d.polygon([(32, 6), (52, 22), (32, 28), (12, 22)], fill=(120, 238, 255, 255))
    d.polygon([(32, 28), (52, 22), (46, 54), (32, 48)], fill=(24, 152, 192, 255))
    d.polygon([(32, 14), (40, 22), (32, 34), (24, 22)], fill=(210, 252, 255, 235))
    im.save(OUT / "gem.png")


def make_flask(name, liquid_col, hi_col):
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([26, 8, 38, 15], fill=(156, 102, 58, 255), outline=(48, 28, 16, 255))  # corcho
    d.rectangle([24, 15, 40, 24], fill=(195, 220, 238, 220), outline=(45, 58, 82, 255))  # cuello
    d.ellipse([14, 24, 50, 56], fill=(195, 220, 238, 190), outline=(45, 58, 82, 255), width=2)
    d.ellipse([17, 30, 47, 53], fill=liquid_col)
    d.ellipse([22, 33, 34, 43], fill=hi_col)
    im.save(OUT / name)


def make_bread():
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([8, 20, 56, 50], fill=(196, 128, 56, 255), outline=(88, 48, 18, 255), width=2)
    d.ellipse([12, 22, 52, 42], fill=(232, 168, 84, 255))
    for x in (22, 32, 42):
        d.line([(x - 3, 27), (x + 3, 34)], fill=(156, 92, 36, 255), width=3)
    im.save(OUT / "bread.png")


def make_steel_sword():
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(52, 8), (56, 12), (24, 44), (20, 40)], fill=(195, 220, 245, 255), outline=(42, 58, 84, 255))
    d.line([(53, 10), (23, 41)], fill=(242, 250, 255, 255), width=2)
    d.line([(16, 36), (28, 48)], fill=(215, 178, 72, 255), width=5)  # guarda
    d.line([(20, 44), (11, 53)], fill=(116, 68, 36, 255), width=5)  # empuñadura
    d.ellipse([(8, 50), (15, 57)], fill=(235, 196, 84, 255))
    im.save(OUT / "steel-sword.png")


def make_amulet():
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.arc([18, 8, 46, 36], 180, 360, fill=(235, 196, 78, 255), width=3)
    d.ellipse([16, 22, 48, 54], fill=(238, 188, 62, 255), outline=(108, 72, 18, 255), width=2)
    d.polygon([(32, 28), (40, 38), (32, 48), (24, 38)], fill=(64, 220, 245, 255))
    im.save(OUT / "amulet.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    make_gem()
    make_flask("health-potion.png", (224, 52, 74, 255), (255, 148, 162, 230))
    make_flask("energy-elixir.png", (245, 186, 48, 255), (255, 240, 148, 230))
    make_bread()
    make_steel_sword()
    make_amulet()
    print("Generated 6 new item assets in", OUT)


if __name__ == "__main__":
    main()
