"""Shared look and sound: themes, animated backgrounds, glow/shadow compositing, camera punch, text, confetti,
instruments, stereo mixer with reverb, and the final loudness-normalised mux. PIL + numpy only."""
import io
import math
import os
import random
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

W, H, FPS, SR = 1080, 1920, 30, 44100
FFMPEG = os.environ.get("FORGE_FFMPEG", "ffmpeg")
_FONTS = Path(__file__).resolve().parents[2] / "assets" / "fonts"
_fc, _font_bytes = {}, {}


def ffflags():
    return 0x08000000 if os.name == "nt" else 0


def font(size, heavy=True):
    """loaded from memory, so the font file is never locked (the updater must be able to replace it)"""
    name = "Poppins-ExtraBold.ttf" if heavy else "Poppins-SemiBold.ttf"
    k = (int(size), name)
    if k not in _fc:
        if name not in _font_bytes:
            _font_bytes[name] = (_FONTS / name).read_bytes()
        _fc[k] = ImageFont.truetype(io.BytesIO(_font_bytes[name]), int(size))
    return _fc[k]


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def fit(d, text, size, maxw, heavy=True):
    f = font(size, heavy)
    while size > 14 and d.textlength(text, font=f) > maxw:
        size -= 2
        f = font(size, heavy)
    return f


def text(d, s, y, size, fill=(255, 255, 255), cx=W / 2, maxw=W - 90, stroke=None, heavy=True):
    """centred, auto-shrunk to fit, dark outline so it reads on any background. y = vertical centre"""
    f = fit(d, s, size, maxw, heavy)
    sw = max(2, f.size // 16) if stroke is None else stroke
    d.text((cx, y), s, font=f, fill=fill, anchor="mm", stroke_width=sw, stroke_fill=(6, 6, 14))


def pill(d, s, y, size, bg, fg=(10, 10, 18), cx=W / 2, maxw=W - 160):
    f = fit(d, s, size, maxw - 60)
    w = d.textlength(s, font=f)
    h = f.size * 1.55
    d.rounded_rectangle((cx - w / 2 - 34, y - h / 2, cx + w / 2 + 34, y + h / 2), radius=h / 2, fill=bg)
    d.text((cx, y), s, font=f, fill=fg, anchor="mm")


def bar(d, p, y, c1, c2, x0=90, x1=W - 90, h=26):
    d.rounded_rectangle((x0, y, x1, y + h), radius=h / 2, fill=(24, 26, 38), outline=(70, 76, 100), width=2)
    xe = x0 + (x1 - x0) * max(0.0, min(1.0, p))
    n = int((xe - x0) // 12)
    for i in range(n):
        d.rectangle((x0 + 8 + i * 12, y + 4, x0 + 8 + i * 12 + 13, y + h - 4), fill=mix(c1, c2, i * 12 / (x1 - x0))) if x0 + 20 + i * 12 < xe else None
    if xe > x0 + h:
        d.ellipse((xe - h * 0.62, y + 2, xe + h * 0.28, y + h - 2), fill=(255, 255, 255))


# ================================================================ themes + backgrounds
# name, top, bottom, accent, accent2, background kind, instrument set
THEMES = [
    ("neon", (12, 8, 40), (2, 2, 12), (0, 230, 255), (255, 60, 200), "grid", "synth"),
    ("space", (14, 10, 34), (1, 1, 8), (150, 170, 255), (255, 190, 90), "stars", "glass"),
    ("aurora", (3, 22, 34), (2, 6, 16), (60, 255, 170), (120, 130, 255), "aurora", "vibes"),
    ("sunset", (52, 14, 46), (12, 4, 18), (255, 170, 60), (255, 70, 130), "synthwave", "marimba"),
    ("ocean", (2, 40, 62), (1, 8, 22), (80, 220, 255), (90, 255, 200), "bubbles", "kalimba"),
    ("ember", (40, 10, 6), (8, 2, 2), (255, 140, 40), (255, 220, 90), "embers", "steel"),
    ("candy", (40, 14, 62), (14, 8, 34), (255, 120, 200), (120, 240, 255), "bokeh", "musicbox"),
    ("forest", (6, 34, 20), (2, 10, 8), (170, 240, 90), (255, 214, 110), "fireflies", "kalimba"),
    ("royal", (22, 8, 48), (6, 2, 18), (255, 210, 90), (170, 110, 255), "rays", "harp"),
    ("steel", (26, 32, 44), (7, 9, 14), (200, 220, 255), (90, 160, 255), "hexes", "bell"),
]
THEME_NAMES = [t[0] for t in THEMES]


def theme(name, tint=None):
    t = next((t for t in THEMES if t[0] == name), THEMES[0])
    th = dict(zip(("name", "top", "bottom", "acc", "acc2", "kind", "sound"), t))
    if tint:                                             # dark version of a reference video's colour
        k = min(1.0, 70.0 / max(1, max(tint)))
        th["top"], th["bottom"] = shade(tint, k), shade(tint, k * 0.3)
    return th


class Background:
    def __init__(self, th, seed=0):
        self.th, self.kind = th, th["kind"]
        rg = np.random.default_rng(seed)
        y = np.linspace(0, 1, H // 4)[:, None, None]
        x = np.linspace(0, 1, W // 4)[None, :, None]
        a = np.array(th["top"], float) * (1 - y) + np.array(th["bottom"], float) * y
        a = np.repeat(a, W // 4, 1)
        yy, xx = np.mgrid[0:H // 4, 0:W // 4]
        for col in (th["acc"], th["acc2"], th["acc"]):                 # soft coloured light pools = depth
            cx, cy, r = rg.uniform(0, W / 4), rg.uniform(60, H / 4 - 60), rg.uniform(70, 150)
            g = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / r ** 2))[..., None]
            a += g * np.array(col, float) * 0.11
        vig = 1 - 0.55 * np.clip(((x - 0.5) ** 2 * 2.2 + (y - 0.5) ** 2 * 1.4), 0, 1)
        a *= vig
        a += rg.uniform(-1.2, 1.2, a.shape[:2])[..., None]
        self.base = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
        r = random.Random(seed)
        n = {"stars": 220, "grid": 40, "aurora": 90, "synthwave": 90, "bubbles": 46, "embers": 90, "bokeh": 30, "fireflies": 60, "rays": 70, "hexes": 36}[self.kind]
        self.pts = [(r.uniform(0, W), r.uniform(0, H), r.uniform(0.2, 1.0), r.uniform(0, 6.28)) for _ in range(n)]
        self._static()

    def _static(self):
        d = ImageDraw.Draw(self.base)
        th, k = self.th, self.kind
        faint = lambda c, t: mix(th["bottom"], c, t)
        if k in ("grid", "synthwave"):
            hz = 1250
            for i in range(14):
                y = hz + (i / 13) ** 2 * (H - hz)
                d.line((0, y, W, y), fill=faint(th["acc2"], 0.30), width=2)
            for i in range(-9, 10):
                d.line((W / 2 + i * 55, hz, W / 2 + i * 330, H), fill=faint(th["acc2"], 0.30), width=2)
            if k == "synthwave":
                for i in range(60, 0, -4):
                    r = 250 * i / 60
                    d.pieslice((W / 2 - r, hz - r, W / 2 + r, hz + r), 180, 360, fill=mix(faint(th["acc"], 0.5), faint(th["acc2"], 0.42), i / 60))
                for i in range(8):
                    d.rectangle((W / 2 - 260, hz - 12 - i * 26, W / 2 + 260, hz - 12 - i * 26 + 3 + (7 - i) * 0.9), fill=self.base.getpixel((20, hz - 12 - i * 26)))
        elif k == "hexes":
            for row in range(24):
                for col in range(10):
                    cx, cy = col * 130 + (65 if row % 2 else 0), row * 92
                    d.polygon([(cx + 62 * math.cos(math.pi / 3 * q + math.pi / 6), cy + 62 * math.sin(math.pi / 3 * q + math.pi / 6)) for q in range(6)],
                              outline=mix(self.base.getpixel((min(W - 1, max(0, cx)), min(H - 1, cy))), th["acc"], 0.09))

    def frame(self, t):
        img = self.base.copy()
        d = ImageDraw.Draw(img, "RGBA")
        th, k = self.th, self.kind
        if k == "aurora":
            for band, col in enumerate((th["acc"], th["acc2"], th["acc"])):
                for x in range(-20, W + 20, 24):
                    y = 260 + band * 190 + 90 * math.sin(x / 210 + t * 0.5 + band * 2) + 40 * math.sin(x / 83 - t * 0.8)
                    d.line((x, y, x, y + 190), fill=col + (14,), width=24)
                    d.line((x, y + 40, x, y + 110), fill=col + (12,), width=24)
        if k == "rays":
            for i in range(14):
                a = i * 2 * math.pi / 14 + t * 0.07
                d.polygon([(W / 2, 960), (W / 2 + 1500 * math.cos(a), 960 + 1500 * math.sin(a)), (W / 2 + 1500 * math.cos(a + 0.18), 960 + 1500 * math.sin(a + 0.18))], fill=th["acc2"] + (10,))
        for i, (x, y, z, ph) in enumerate(self.pts):
            tw = 0.5 + 0.5 * math.sin(t * (1 + z * 2) + ph)
            col = th["acc"] if i % 3 else th["acc2"]
            if k in ("bubbles", "embers"):
                yy = (y - t * (30 + 90 * z)) % H
                xx = x + 18 * math.sin(t * z * 2 + ph)
                if k == "bubbles":
                    r = 5 + 20 * z * z
                    d.ellipse((xx - r, yy - r, xx + r, yy + r), outline=col + (45,), width=2)
                else:
                    r = 1.5 + 3 * z
                    d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=col + (int(130 * tw),))
            elif k in ("bokeh", "fireflies", "hexes"):
                xx, yy = x + 40 * math.sin(t * 0.25 + ph), (y - t * 10 * z) % H
                r = (18 + 50 * z) if k == "bokeh" else (2 + 3 * z)
                if k == "bokeh":
                    d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=col + (int(14 + 12 * tw),))
                else:
                    d.ellipse((xx - r * 3, yy - r * 3, xx + r * 3, yy + r * 3), fill=col + (int(18 * tw),))
                    d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=col + (int(60 + 130 * tw),))
            else:
                r = 0.8 + 2.2 * z * z
                yy = (y + t * 5 * z) % H
                d.ellipse((x - r, yy - r, x + r, yy + r), fill=(210, 220, 255, int(30 + 140 * tw * z)))
        return img


# ================================================================ compositing
def _up(small):
    return small.resize((W, H), Image.BILINEAR)


def glow(img, src=None, strength=1.0, radius=7):
    """add a soft bloom of src (default: the bright parts of img) onto img"""
    q = (src if src is not None else img).reduce(8)
    if src is None:
        q = q.point(lambda v: max(0, v - 130) * 2)
    q = q.filter(ImageFilter.GaussianBlur(radius / 2))
    if strength != 1.0:
        q = q.point(lambda v: int(min(255, v * strength)))
    return ImageChops.add(img, _up(q))


_keys = {}


def layer_over(bg, fg, key, bloom=1.0):
    """fg was drawn on a flat colour `key`: put what is brighter than that colour on top of bg, with glow.
    Only the area that was actually drawn is processed (this is the hot path of the renderer)."""
    if key not in _keys:
        _keys[key] = Image.new("RGB", (W, H), key)
    diff = ImageChops.subtract(fg, _keys[key])
    box = diff.getbbox()
    if not box:
        return bg
    box = (max(0, box[0] // 8 * 8 - 32), max(0, box[1] // 8 * 8 - 32), min(W, (box[2] // 8 + 5) * 8), min(H, (box[3] // 8 + 5) * 8))
    diff = diff.crop(box)
    mask = diff.convert("L", (1.0, 1.0, 1.0, 0)).point(lambda v: min(255, max(0, v - 5) * 7))
    out = bg.crop(box)
    out.paste(fg.crop(box), (0, 0), mask)
    if bloom:
        q = diff.reduce(8)
        k = bloom * min(1.0, 22.0 / (sum(ImageStat.Stat(q).mean) / 3 + 6))     # large bright areas get less, or they wash out
        q = q.filter(ImageFilter.GaussianBlur(3.5)).point(lambda v: int(v * k))
        out = ImageChops.add(out, q.resize(out.size, Image.BILINEAR))
    bg.paste(out, box)
    return bg


class Camera:
    """short zoom punch + shake on big impacts"""
    def __init__(self):
        self.z, self.s, self.t = 0.0, 0.0, 0.0
        self.cx, self.cy, self.zoom = W / 2, H / 2, 1.0

    def punch(self, z=0.03, s=8.0):
        self.z, self.s = max(self.z, z), max(self.s, s)

    def apply(self, img, dt=1 / FPS):
        self.t += dt
        z = self.zoom * (1 + self.z)
        dx, dy = self.s * math.sin(self.t * 71), self.s * math.cos(self.t * 53)
        self.z *= math.exp(-dt * 9)
        self.s *= math.exp(-dt * 8)
        if z <= 1.002 and abs(dx) + abs(dy) < 0.8:
            return img
        z = max(z, 1.012)
        w, h = W / z, H / z
        x0 = min(max(0.0, self.cx - w / 2 + dx), W - w)
        y0 = min(max(0.0, self.cy - h / 2 + dy), H - h)
        return img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))


class Confetti:
    def __init__(self, seed=1, cols=None):
        self.r = random.Random(seed)
        self.p = []
        self.cols = cols or [(255, 80, 110), (255, 210, 60), (80, 230, 140), (80, 170, 255), (200, 110, 255), (255, 255, 255)]

    def cannon(self, n=90):
        for side, x in ((1, -20), (-1, W + 20)):
            for _ in range(n):
                self.p.append([x, self.r.uniform(1100, 1500), side * self.r.uniform(200, 900), self.r.uniform(-1700, -500), self.r.choice(self.cols),
                               self.r.uniform(8, 18), self.r.uniform(0, 6.28), self.r.uniform(-9, 9)])

    def draw(self, d, dt=1 / FPS):
        for q in self.p:
            q[3] += 900 * dt
            q[2] *= 1 - 0.9 * dt
            q[3] *= 1 - 0.9 * dt
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            q[6] += q[7] * dt
            s, a = q[5], q[6]
            ux, uy = math.cos(a) * s, math.sin(a) * s
            vx, vy = -math.sin(a) * s * 0.45 * math.cos(a * 1.7), math.cos(a) * s * 0.45 * math.cos(a * 1.7)
            d.polygon([(q[0] + ux + vx, q[1] + uy + vy), (q[0] - ux + vx, q[1] - uy + vy), (q[0] - ux - vx, q[1] - uy - vy), (q[0] + ux - vx, q[1] + uy - vy)], fill=q[4])
        self.p = [q for q in self.p if q[1] < H + 40]


_orb = {}


def orb(col, r):
    """glossy 3-D ball sprite (RGBA), cached"""
    k = (col, int(r))
    if k not in _orb:
        r = int(r)
        s = r * 4
        yy, xx = np.mgrid[0:s, 0:s]
        nx, ny = (xx - s / 2 + 0.5) / (s / 2), (yy - s / 2 + 0.5) / (s / 2)
        rr = nx * nx + ny * ny
        nz = np.sqrt(np.clip(1 - rr, 0, 1))
        light = np.clip(-0.45 * nx - 0.6 * ny + 0.66 * nz, 0, 1)
        c = np.array(col, float)
        rgb = c * (0.28 + 0.85 * light)[..., None]
        spec = np.clip(1 - (((nx + 0.34) ** 2 + (ny + 0.42) ** 2) / 0.07), 0, 1) ** 1.5
        rgb += spec[..., None] * 230
        rim = np.clip((rr - 0.72) / 0.28, 0, 1)
        rgb += rim[..., None] * (c * 0.35 + 40)
        a = np.where(rr <= 1, 255, 0)
        im = np.dstack([np.clip(rgb, 0, 255), a]).astype(np.uint8)
        _orb[k] = Image.fromarray(im, "RGBA").resize((r * 2, r * 2), Image.LANCZOS)
    return _orb[k]


def paste_orb(img, x, y, r, col):
    im = orb(tuple(int(c) for c in col), max(2, r))
    img.paste(im, (int(x - im.width / 2), int(y - im.height / 2)), im)


# ================================================================ audio
def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _partials(f, t, spec):
    s = np.zeros(len(t))
    for ratio, amp, decay in spec:
        if f * ratio < SR * 0.45:
            s += amp * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t * decay)
    return s


_PARTIALS = {
    "piano": (((1, 1, 2.4), (2.002, .55, 3.4), (3.006, .28, 4.8), (4.012, .15, 6.3), (5.02, .08, 8), (6.03, .04, 10)), .004, .06, 2.0),
    "epiano": (((1, 1, 2.2), (2, .22, 4), (3, .06, 6), (7.1, .10, 18)), .004, .02, 2.0),
    "marimba": (((1, 1, 7), (3.93, .35, 24), (9.2, .08, 40)), .002, .10, 1.0),
    "xylo": (((1, 1, 6.5), (3.9, .45, 22), (9.2, .15, 45)), .002, .12, 1.0),
    "vibes": (((1, 1, 2.0), (4, .28, 6), (10, .05, 20)), .003, .03, 2.2),
    "glock": (((1, 1, 3.6), (2.76, .35, 8), (5.4, .18, 14)), .001, .05, 1.6),
    "bell": (((0.5, .22, 1.6), (1, 1, 2.6), (2.0, .3, 3.5), (2.76, .4, 5), (5.4, .2, 9)), .002, .04, 2.0),
    "glass": (((1, 1, 4.5), (2.32, .4, 7), (4.25, .16, 12)), .004, .02, 1.6),
    "kalimba": (((1, 1, 4.2), (5.9, .22, 20), (2.0, .08, 8)), .002, .09, 1.4),
    "steel": (((1, 1, 3.6), (2.0, .6, 5), (3.0, .28, 8), (4.1, .1, 12)), .003, .05, 1.5),
    "harp": (((1, 1, 3.0), (2, .4, 5), (3, .2, 7), (4, .1, 9), (5, .05, 12)), .003, .05, 1.8),
    "musicbox": (((1, 1, 3.8), (3.0, .16, 9), (6.8, .22, 15)), .001, .04, 1.6),
    "synth": (((1, 1, 4.5), (1.006, .6, 4.5), (2, .3, 7), (3, .18, 9), (5, .07, 12)), .006, .0, 1.1),
    "organ": (((1, 1, 1.5), (2, .45, 1.8), (3, .25, 2.2), (4, .12, 2.5)), .02, .0, 1.1),
}
INSTRUMENTS = list(_PARTIALS) + ["drum"]
_vc = {}


def voice(kind, midi):
    """one note of an instrument, mono float32, cached"""
    k = (kind, round(float(midi), 2))
    if k not in _vc:
        f = hz(midi)
        if kind == "drum":                               # tuned drum: pitch drop + skin noise
            t = np.arange(int(0.9 * SR)) / SR
            s = np.sin(2 * np.pi * (f * t + f * 0.6 * (1 - np.exp(-t * 40)) / 40)) * np.exp(-t * 6.5)
            s += 0.35 * np.sin(2 * np.pi * f * 1.59 * t) * np.exp(-t * 14)
            s += (np.random.default_rng(3).random(len(t)) * 2 - 1) * np.exp(-t * 130) * 0.25
        else:
            spec, att, click, dur = _PARTIALS.get(kind, _PARTIALS["piano"])
            t = np.arange(int(dur * SR)) / SR
            s = _partials(f, t, spec) * np.minimum(1, t / att)
            if click:
                s += (np.random.default_rng(7).random(len(t)) * 2 - 1) * np.exp(-t * 500) * click
            s *= np.minimum(1, (dur - t) / 0.08)
        _vc[k] = s.astype(np.float32)
    return _vc[k]


def _noise(n, seed):
    return (np.random.default_rng(seed).random(n) * 2 - 1).astype(np.float32)


class Mix:
    def __init__(self, seconds):
        self.n = int(seconds * SR) + SR * 2
        self.L = np.zeros(self.n, np.float32)
        self.R = np.zeros(self.n, np.float32)
        self.send = np.zeros(self.n, np.float32)

    def put(self, t, s, vol=1.0, pan=0.0, rev=0.2):
        i = int(round(t * SR))
        if i >= self.n or i < 0:
            return
        s = s[:self.n - i] * vol
        a = (max(-1.0, min(1.0, pan)) + 1) * math.pi / 4
        self.L[i:i + len(s)] += s * (math.cos(a) * 1.414)
        self.R[i:i + len(s)] += s * (math.sin(a) * 1.414)
        if rev:
            self.send[i:i + len(s)] += s * rev

    def note(self, t, midi, kind="piano", vol=0.2, pan=0.0, rev=0.22):
        self.put(t, voice(kind, midi), vol, pan, rev)

    def tick(self, t, vol=0.05, pan=0.0, tone=1.0, seed=1):
        n = int(0.03 * SR)
        x = np.arange(n) / SR
        s = np.diff(_noise(n + 1, seed)) * np.exp(-x * 260 * tone)
        self.put(t, s.astype(np.float32), vol, pan, 0.05)

    def thump(self, t, vol=0.4, f=60.0):
        n = int(0.5 * SR)
        x = np.arange(n) / SR
        s = np.sin(2 * np.pi * (f * x + f * 1.8 * (1 - np.exp(-x * 24)) / 24)) * np.exp(-x * 9)
        self.put(t, s.astype(np.float32), vol, 0, 0.1)

    def crack(self, t, vol=0.25, v=0.5, pan=0.0, seed=1):
        n = int(0.2 * SR)
        x = np.arange(n) / SR
        s = np.diff(_noise(n + 1, seed)) * np.exp(-x * (28 + 20 * v)) * 0.6 + np.sin(2 * np.pi * (150 + 90 * v) * x) * np.exp(-x * 30) * 0.5
        self.put(t, s.astype(np.float32), vol, pan, 0.15)

    def laser(self, t, vol=0.05, f=900.0, pan=0.0):
        n = int(0.11 * SR)
        x = np.arange(n) / SR
        s = np.sin(2 * np.pi * (f * 0.4 * x + f * (1 - np.exp(-x * 30)) / 30)) * np.exp(-x * 34)
        self.put(t, s.astype(np.float32), vol, pan, 0.06)

    def whoosh(self, t, dur=0.7, vol=0.12, seed=4):
        n = int(dur * SR)
        x = np.linspace(0, 1, n)
        nz = _noise(n, seed)
        k = np.ones(24, np.float32) / 24
        s = np.convolve(nz, k, "same") * np.sin(np.pi * x) ** 2 * 3
        self.put(t, s.astype(np.float32), vol, 0, 0.3)

    def riser(self, t, dur=2.5, vol=0.09):
        n = int(dur * SR)
        x = np.arange(n) / SR
        u = x / dur
        s = (np.sin(2 * np.pi * (180 * x + 260 * x * u * u)) * 0.5 + _noise(n, 9) * 0.25 * u) * u ** 2 * np.minimum(1, (dur - x) / 0.04)
        self.put(t, s.astype(np.float32), vol, 0, 0.35)

    def fanfare(self, t, root=60, kind="bell", vol=0.2):
        self.thump(t, 0.7, 48)
        self.whoosh(t - 0.3, 0.6, 0.1)
        for j, m in enumerate((0, 4, 7, 12, 16, 19, 24)):
            self.note(t + 0.09 * j, root + m, kind, vol, (j - 3) / 4, 0.45)
        for m in (0, 4, 7, 12):
            self.note(t + 0.75, root + m, "vibes", vol * 0.7, 0, 0.4)

    def pad(self, root, dur, vol=0.018):
        """quiet evolving chord bed"""
        t = np.arange(int(dur * SR)) / SR
        for j, (m, pan) in enumerate(((0, -0.5), (7, 0.5), (12, -0.15), (16, 0.15))):
            f = hz(root + m)
            s = (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 1.004 * t)) * (0.7 + 0.3 * np.sin(2 * np.pi * t / (7 + j * 2)))
            env = np.minimum(1, t / 3) * np.minimum(1, (dur - t) / 2)
            self.put(0, (s * env).astype(np.float32), vol, pan, 0.2)

    def save(self, path, dur, wet=0.5):
        rg = np.random.default_rng(11)
        m = int(1.4 * SR)
        x = np.arange(m) / SR
        n = int(dur * SR)
        size = 1 << int(math.ceil(math.log2(n + m)))
        S = np.fft.rfft(self.send[:n], size)
        out = []
        for ch in (self.L, self.R):                      # decorrelated reverb tail per side
            ir = (rg.random(m) * 2 - 1) * np.exp(-x * 4.2)
            ir[:int(0.012 * SR)] = 0
            ir = np.convolve(ir, np.ones(6) / 6, "same")
            ir /= math.sqrt(float((ir * ir).sum()))
            w = np.fft.irfft(S * np.fft.rfft(ir, size), size)[:n]
            out.append(ch[:n] + (w * wet).astype(np.float32))
        a = np.stack(out, 1)
        a *= np.clip((dur - np.arange(n) / SR) / 0.8, 0, 1)[:, None]
        a /= max(1e-6, float(np.abs(a).max())) / 0.9
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((a * 32767).astype(np.int16).tobytes())


# ================================================================ video out + mux
class Video:
    def __init__(self, tmp, crf=20):
        self.tmp = Path(tmp)
        self.p = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                                   "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-maxrate", "12M", "-bufsize", "24M",
                                   "-pix_fmt", "yuv420p", "-g", "60", str(self.tmp)], stdin=subprocess.PIPE, creationflags=ffflags())

    def write(self, img):
        self.p.stdin.write(img.tobytes())

    def close(self):
        self.p.stdin.close()
        self.p.wait()


def loudness(path):
    """integrated LUFS and true peak dBFS of a file"""
    e = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, creationflags=ffflags()).stderr
    s = e[e.rfind("Summary:"):]
    try:
        return float(s.split("I:")[1].split("LUFS")[0]), float(s.split("Peak:")[1].split("dBFS")[0])
    except Exception:
        return None, None


def mux(video, wav, out, target=-14.0):
    """gain to the target loudness with a peak limiter, then mux; sharp percussion can overshoot in AAC, so the result is checked"""
    cur, _ = loudness(wav)
    gain = 0.0 if cur is None else target - cur
    norm = Path(str(wav) + ".n.wav")
    for limit in (0.79, 0.6, 0.45, 0.36):
        for _ in range(3):                               # the limiter eats a little level: correct and repeat
            subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(wav), "-af",
                            f"volume={gain:.2f}dB,aresample=176400,alimiter=limit={limit}:attack=2:release=60:level=false,aresample={SR}", str(norm)],
                           check=True, creationflags=ffflags())
            got, _p = loudness(norm)
            if got is None or abs(got - target) < 0.4:
                break
            gain += target - got
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(video), "-i", str(norm), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", "-movflags", "+faststart", str(out)], check=True, creationflags=ffflags())
        _l, peak = loudness(out)
        if peak is None or peak <= -0.5:
            break
    for f in (Path(video), Path(wav), norm):
        f.unlink(missing_ok=True)
