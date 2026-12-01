"""Ciclo día/noche, iluminación dinámica (a baja resolución) y clima."""
import math
import os
import random
import sys
import pygame
from .. import settings as S
from ..util import lerp

_IS_FAST = (
    sys.platform in ("android", "emscripten")
    or "pygbag" in sys.modules
    or "ANDROID_ARGUMENT" in os.environ
    or hasattr(sys, "getandroidapilevel")
)
SCALE = 6 if _IS_FAST else 4   # 1/6 en móvil/Web para 60+ FPS, 1/4 en escritorio

# (hora 0..1, multiplicador de color de la luz ambiente, oscuridad 0..255 para la lógica del juego)
_KEYS = [
    (0.00, (50, 62, 124), 205),
    (0.20, (52, 64, 128), 200),
    (0.265, (190, 120, 112), 110),
    (0.32, (255, 206, 172), 36),
    (0.40, (255, 255, 255), 0),
    (0.64, (255, 255, 255), 0),
    (0.72, (255, 202, 152), 54),
    (0.79, (172, 96, 112), 130),
    (0.86, (54, 64, 126), 196),
    (1.00, (50, 62, 124), 205),
]


def ambient(t):
    """(color multiplicador, oscuridad) para la hora del día t (0..1; 0 = medianoche)."""
    t = t % 1.0
    for (t0, c0, a0), (t1, c1, a1) in zip(_KEYS, _KEYS[1:]):
        if t0 <= t <= t1:
            k = (t - t0) / (t1 - t0)
            k = k * k * (3 - 2 * k)
            return tuple(int(lerp(c0[i], c1[i], k)) for i in range(3)), lerp(a0, a1, k)
    return _KEYS[0][1], _KEYS[0][2]


def clock_text(t):
    minutes = int(((t * 24.0) % 24.0) * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


_glow_cache = {}


def _glow(radius, color, intensity):
    """Gradiente radial suave por píxel (sin anillos concéntricos, cacheado)."""
    key = (int(radius), color, int(intensity) // 8)
    s = _glow_cache.get(key)
    if s is None:
        r = max(4, int(radius))
        d = r * 2
        s = pygame.Surface((d, d))
        k_int = (int(intensity) // 8 * 8) / 255.0
        try:
            import numpy as np
            yy, xx = np.ogrid[:d, :d]
            dist = np.sqrt((xx - r + 0.5) ** 2 + (yy - r + 0.5) ** 2) / float(r)
            t = np.clip(1.0 - dist, 0.0, 1.0)
            falloff = (t * t * (3.0 - 2.0 * t)) ** 1.25 * k_int
            arr = np.zeros((d, d, 3), dtype=np.uint8)
            arr[:, :, 0] = np.clip(falloff * color[0], 0, 255).astype(np.uint8)
            arr[:, :, 1] = np.clip(falloff * color[1], 0, 255).astype(np.uint8)
            arr[:, :, 2] = np.clip(falloff * color[2], 0, 255).astype(np.uint8)
            pygame.surfarray.blit_array(s, arr)
        except Exception:
            s.fill((0, 0, 0))
            inv_r = 1.0 / r
            pa = pygame.PixelArray(s)
            for y in range(d):
                dy = (y - r + 0.5) * inv_r
                dy2 = dy * dy
                for x in range(d):
                    dx = (x - r + 0.5) * inv_r
                    dist2 = dx * dx + dy2
                    if dist2 < 1.0:
                        t = 1.0 - math.sqrt(dist2)
                        f = (t * t * (3.0 - 2.0 * t)) * k_int
                        pa[x, y] = (int(color[0] * f), int(color[1] * f), int(color[2] * f))
            del pa
        try:
            if pygame.display.get_surface():
                s = s.convert()
        except Exception:
            pass
        if len(_glow_cache) >= 256:
            _glow_cache.pop(next(iter(_glow_cache)), None)
        _glow_cache[key] = s
    return s


class Lighting:
    def __init__(self):
        try:
            self.layer = pygame.Surface((S.SCREEN_W // SCALE + 2, S.SCREEN_H // SCALE + 2)).convert()
            self.scaled_layer = pygame.Surface((S.SCREEN_W + SCALE * 2, S.SCREEN_H + SCALE * 2)).convert()
        except Exception:
            self.layer = pygame.Surface((S.SCREEN_W // SCALE + 2, S.SCREEN_H // SCALE + 2))
            self.scaled_layer = pygame.Surface((S.SCREEN_W + SCALE * 2, S.SCREEN_H + SCALE * 2))
        self._vignette = self._build_vignette()

    def _build_vignette(self):
        """Viñeta atmosférica continua por píxel (sin bandas) cacheada una sola vez."""
        vw, vh = 160, 90
        v = pygame.Surface((vw, vh), pygame.SRCALPHA)
        try:
            import numpy as np
            yy, xx = np.ogrid[:vh, :vw]
            nx = (xx - vw * 0.5) / (vw * 0.5)
            ny = (yy - vh * 0.5) / (vh * 0.5)
            dist = np.sqrt(nx * nx + ny * ny)
            t = np.clip((dist - 0.55) / 0.85, 0.0, 1.0)
            alpha = (t * t * (3.0 - 2.0 * t) * 115.0).astype(np.uint8)
            v.fill((4, 6, 14, 0))
            pa = pygame.surfarray.pixels_alpha(v)
            pa[:] = alpha.T
            del pa
        except Exception:
            cx, cy = vw * 0.5, vh * 0.5
            for y in range(vh):
                ny = (y - cy) / cy
                for x in range(vw):
                    nx = (x - cx) / cx
                    d = math.sqrt(nx * nx + ny * ny)
                    t = max(0.0, min(1.0, (d - 0.55) / 0.85))
                    a = int(t * t * (3.0 - 2.0 * t) * 110)
                    if a > 0:
                        v.set_at((x, y), (4, 6, 14, a))
        try:
            return pygame.transform.smoothscale(v, (S.SCREEN_W, S.SCREEN_H))
        except Exception:
            return pygame.transform.scale(v, (S.SCREEN_W, S.SCREEN_H))

    def render(self, screen, cx, cy, amb, darkness, lights, use_vignette=True):
        """amb: color multiplicador ambiente. lights: [(x, y, radio, intensidad 0..255, (r,g,b))]"""
        if min(amb) >= 252 and not lights:
            return                                           # pleno día: nada que hacer
        lay = self.layer
        lay.fill(amb)
        w, h = lay.get_size()
        for (x, y, r, inten, col) in lights:
            sx, sy = (x - cx) / SCALE, (y - cy) / SCALE
            rr = r / SCALE
            if sx < -rr or sy < -rr or sx > w + rr or sy > h + rr:
                continue
            g = _glow(rr, col, inten)
            lay.blit(g, (int(sx - rr), int(sy - rr)), special_flags=pygame.BLEND_RGB_ADD)

        is_fast_mode = (
            sys.platform in ("android", "emscripten")
            or "pygbag" in sys.modules
            or "ANDROID_ARGUMENT" in os.environ
            or hasattr(sys, "getandroidapilevel")
        )
        if is_fast_mode:
            big = pygame.transform.scale(lay, (S.SCREEN_W + SCALE * 2, S.SCREEN_H + SCALE * 2), self.scaled_layer)
        else:
            try:
                big = pygame.transform.smoothscale(lay, (S.SCREEN_W + SCALE * 2, S.SCREEN_H + SCALE * 2), self.scaled_layer)
            except (TypeError, pygame.error):
                big = pygame.transform.scale(lay, (S.SCREEN_W + SCALE * 2, S.SCREEN_H + SCALE * 2))
        screen.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        if use_vignette and not is_fast_mode and darkness > 45 and self._vignette:
            screen.blit(self._vignette, (0, 0))


class Weather:
    """Lluvia ocasional (sólo en superficie). Sin nieve = lluvia; en bioma nevado = nieve."""

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.intensity = 0.0
        self.target = 0.0
        self.timer = self.rng.uniform(60, 150)
        self.drops = []
        self.snow = False

    @property
    def raining(self):
        return self.intensity > 0.15

    def deterministic_target(self, seed, elapsed):
        """Calcula el objetivo climático determinista a partir de (seed, elapsed) para multijugador."""
        bucket = int(max(0.0, elapsed) // 110.0)
        if bucket == 0:
            return 0.0
        h = ((int(seed) * 1103515245 + bucket * 2654435761) ^ (bucket * 0x9E3779B9)) & 0xFFFFFFFF
        roll = (h % 100) / 100.0
        if roll < 0.28:
            return [0.5, 0.8, 1.0][(h >> 8) % 3]
        return 0.0

    def update(self, dt, outdoors=True, snow=False, elapsed=None, seed=0):
        self.snow = snow
        if elapsed is not None:
            self.target = self.deterministic_target(seed, elapsed)
        else:
            self.timer -= dt
            if self.timer <= 0:
                if self.target > 0:
                    self.target = 0.0
                    self.timer = self.rng.uniform(100, 260)
                else:
                    self.target = self.rng.choice([0.5, 0.8, 1.0])
                    self.timer = self.rng.uniform(40, 110)
        goal = self.target if outdoors else 0.0
        self.intensity += (goal - self.intensity) * min(1.0, dt * 0.4)
        want = int(self.intensity * (90 if not snow else 70))
        W, H = S.SCREEN_W, S.SCREEN_H
        while len(self.drops) < want:
            self.drops.append([self.rng.uniform(0, W), self.rng.uniform(-H, 0), self.rng.uniform(0.7, 1.2)])
        if len(self.drops) > want:
            del self.drops[want:]
        sp = 900 if not snow else 90
        for d in self.drops:
            d[1] += sp * d[2] * dt
            d[0] += (-80 if not snow else math.sin(d[1] * 0.02) * 30) * dt
            if d[1] > H:
                d[1] = self.rng.uniform(-60, -4)
                d[0] = self.rng.uniform(0, W + 80)

    def draw(self, screen):
        if self.intensity < 0.08:
            return
        if not self.snow:
            col = (176, 196, 232)
            for x, y, k in self.drops:
                pygame.draw.line(screen, col, (int(x), int(y)), (int(x - 4), int(y + 12 * k)), 1)
        else:
            for x, y, k in self.drops:
                pygame.draw.rect(screen, (245, 248, 255), (int(x), int(y), 3, 3))
