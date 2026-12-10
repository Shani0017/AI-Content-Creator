"""Shared engine for the ASMR ball-simulation series: pacing governor, particles, audio synth, renderer."""
import math, os, random, subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import fx

W, H, FPS = 1080, 1920, 30
HERE = Path(__file__).resolve().parent
FFMPEG = os.environ.get("FORGE_FFMPEG", "ffmpeg")
IMPACT, ARIAL = "C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/arialbd.ttf"
PENT = [0, 2, 4, 7, 9]
MAJOR = [0, 2, 4, 5, 7, 9, 11]
_fc = {}


def font(sz, f=IMPACT):
    k = (sz, f)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(f, sz)
    return _fc[k]


def ctext(d, text, y, fnt, fill, shadow=True):
    w = d.textlength(text, font=fnt)
    if shadow:
        d.text(((W - w) / 2 + 3, y + 3), text, font=fnt, fill=(0, 0, 0))
    d.text(((W - w) / 2, y), text, font=fnt, fill=fill)


def hsv(h, s=0.8, v=1.0):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


def reflect(vx, vy, nx, ny):
    dot = vx * nx + vy * ny
    return vx - 2 * dot * nx, vy - 2 * dot * ny


class Sim:
    TITLE, SUB = "SIM", "RULE"
    T_END = 68.0
    SEED = 1
    THEME = None
    TINT = None   # background colour taken from a reference video
    HOOK = "WAIT FOR 100%"
    BG = (8, 10, 18)
    ACC = (120, 200, 255)
    SOUND = "pluck"
    SCALE = PENT
    BASE_NOTE = 220.0
    COUNTER = "PROGRESS"
    TIMESCALE = False
    FIN = 0.97
    TS = True   # False: constant real-time physics (batch 2)
    HONEST = False  # True: every contact counts, pacing via time-scale, p = rem/M

    def __init__(self):
        self.rng = random.Random(self.SEED)
        self.t = 0.0
        self.p = 0.0
        self.events = []
        self.parts = []
        self.done_at = None
        self.rings = []
        self.setup()

    # ---- pacing governor: damage scales so progress tracks a schedule, whatever the sim does
    def target(self):
        x = min(1.0, self.t / self.T_END)
        return x * x * (3 - 2 * x) * 0.55 + x * 0.45

    def gain(self):
        return max(0.04, min(7.0, 1.0 + 7.0 * (self.target() - self.p)))

    def add(self, w):
        if self.done_at is None:
            self.p = min(1.0, self.p + w * self.gain())

    def quota(self, total, removed):
        return int(self.p * total + 1e-9) - removed

    # ---- helpers
    def ev(self, kind="hit", v=0.5):
        self.events.append((self.t, kind, v))

    def burst(self, x, y, col, n=8, sp=240, life=0.55):
        if n >= 5 and len(self.rings) < 20:
            self.rings.append((x, y, self.t, col, 40 + min(80, n * 3)))
        for _ in range(n):
            a = self.rng.uniform(0, 6.283)
            s = self.rng.uniform(sp * 0.3, sp)
            self.parts.append([x, y, math.cos(a) * s, math.sin(a) * s, life, col])

    def tick_parts(self, dt):
        for q in self.parts:
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            q[4] -= dt
        self.parts = [q for q in self.parts if q[4] > 0]

    def draw_parts(self, d):
        self.rings = [r for r in self.rings if self.t - r[2] < 0.3]
        for x, y, t0, col, size in self.rings:                      # impact shockwave
            u = (self.t - t0) / 0.3
            r = 8 + size * u
            d.ellipse((x - r, y - r, x + r, y + r), outline=tuple(int(c * (1 - u) * 0.85) for c in col), width=max(1, int(5 * (1 - u))))
        for q in self.parts:                                        # glowing spark streaks
            a = max(0.0, min(1.0, q[4] / 0.4))
            col = tuple(int(min(255, c * 0.8 + 70) * a) for c in q[5])
            d.line((q[0] - q[2] * 0.035, q[1] - q[3] * 0.035, q[0], q[1]), fill=col, width=max(2, int(5 * a)))
            d.ellipse((q[0] - 3 * a - 1, q[1] - 3 * a - 1, q[0] + 3 * a + 1, q[1] + 3 * a + 1), fill=col)

    LIST, AIDX = None, 3

    def sweep(self):
        """finale: clear one leftover element with its normal effect; False when none left"""
        for it in getattr(self, self.LIST):
            if it[self.AIDX]:
                it[self.AIDX] = False
                self.rem += 1
                self.burst(it[0], it[1], hsv(self.rem / self.M), 6, 240, 0.5)
                self.ev("hit", (self.rem / self.M) % 1)
                self.p = min(0.999, self.rem / self.M)
                return True
        return False

    # ---- per-sim overrides
    def setup(self):
        pass

    def physics(self, dt):
        pass

    def draw(self, d):
        pass

    def stats(self):
        return []

    # ---- loop
    def step(self, dt):
        self.t += dt
        sdt = dt
        if (self.HONEST or self.TIMESCALE) and self.TS and self.done_at is None:
            sdt = dt * max(0.9, min(2.0, self.gain()))
        n = max(1, math.ceil(sdt / (1 / 180)))
        for _ in range(n):
            self.physics(sdt / n)
        if self.HONEST and self.done_at is None:
            self.p = min(1.0, self.rem / self.M)
            if self.p >= self.FIN:
                self.p = min(self.p, 0.999)
                self._sw = getattr(self, '_sw', 0) + 1
                if self._sw % 3 == 0 and not self.sweep():
                    self.p = 1.0
        self.tick_parts(dt)
        if self.p >= 1.0 and self.done_at is None:
            self.done_at = self.t
            self.ev("boom")
            for _ in range(10):
                self.burst(self.rng.uniform(150, 930), self.rng.uniform(500, 1500), hsv(self.rng.random()), 26, 420, 1.2)
        return self.done_at is not None and self.t > self.done_at + 3.5

    def hud(self, d):
        th = getattr(self, "_th", None) or fx.theme(self.THEME or "neon")
        fx.text(d, self.TITLE, 150, 96)
        fx.pill(d, self.SUB.replace("  -  ", " \u2022 "), 268, 34, th["acc"])
        done = self.done_at is not None
        pct = 100 if done else int(self.p * 100)
        fx.text(d, f"{self.COUNTER}  {pct}%", 1712, 54)
        fx.bar(d, 1.0 if done else self.p, 1752, th["acc2"], th["acc"])
        s = self.stats()
        if s:
            fx.text(d, s[0], 1822, 36, fill=(210, 216, 235), heavy=False)

    def draw_trails(self, d):
        """fading comet tail behind every moving ball (drawing only, reads the positions)"""
        balls = getattr(self, "balls", None) or ([self.ball] if hasattr(self, "ball") else [])
        if not isinstance(balls, list) or len(balls) > 90:
            return
        old, new = getattr(self, "_trl", {}), {}
        acc = self._th["acc"]
        for b in balls:
            if not isinstance(b, list) or len(b) < 4 or not (0 <= b[0] <= W and 250 <= b[1] <= 1750):
                continue
            tr = old.get(id(b), []) + [(b[0], b[1])]
            if len(tr) > 1 and math.hypot(tr[-1][0] - tr[-2][0], tr[-1][1] - tr[-2][1]) > 160:
                tr = tr[-1:]
            tr = new[id(b)] = tr[-8:]
            for i in range(1, len(tr)):
                k = i / len(tr)
                d.line((tr[i - 1], tr[i]), fill=tuple(int(c * k * 0.75) for c in acc), width=max(2, int(12 * k)))
        self._trl = new

    # ---- full frame: the sim's own drawing, lit and composited over an animated themed background
    def render_frame(self):
        if not hasattr(self, "_bg"):
            self._th = fx.theme(self.THEME or fx.THEME_NAMES[self.SEED % len(fx.THEME_NAMES)], self.TINT)
            self._bg = fx.Background(self._th, self.SEED)
            self._cam = fx.Camera()
            self._conf = fx.Confetti(self.SEED)
            self._seen = 0
        for t, k, v in self.events[self._seen:]:
            if k == "boom":
                self._cam.punch(0.05, 16)
            elif k == "special":
                self._cam.punch(0.018, 4)
        self._seen = len(self.events)
        fg = Image.new("RGB", (W, H), self.BG)
        d = ImageDraw.Draw(fg)
        self.draw_trails(d)
        self.draw(d)
        self.draw_parts(d)
        img = fx.layer_over(self._bg.frame(self.t), fg, self.BG)
        img = self._cam.apply(img)
        d = ImageDraw.Draw(img)
        self.hud(d)
        if self.done_at is None:
            if self.t < 3.2 and self.HOOK:
                fx.pill(d, self.HOOK, 365, 40, (255, 255, 255))
        else:
            img = finale(self, img)
        return img


def finale(sim, img):
    """flash, confetti cannons and a clear 'done' card"""
    u = sim.t - sim.done_at
    if not sim._conf.p and u < 0.5:
        sim._conf.cannon(80)
    if u < 0.18:
        img = Image.blend(img, Image.new("RGB", img.size, (255, 255, 255)), 0.7 * (1 - u / 0.18))
    d = ImageDraw.Draw(img)
    sim._conf.draw(d)
    k = min(1.0, u / 0.25)
    pop = 1 + 0.25 * math.sin(math.pi * k) * (1 - k)
    d.rounded_rectangle((100, 800, W - 100, 1090), radius=46, fill=(10, 10, 20), outline=sim._th["acc"], width=6)
    fx.text(d, "100% COMPLETE!", 905, int(100 * (0.6 + 0.4 * k) * pop), (255, 224, 90), maxw=W - 260)
    fx.text(d, f"DONE IN {int(round(sim.done_at))} SECONDS", 1015, 42, maxw=W - 260)
    return img


# ================================================================ audio
def make_audio(sim, dur, path):
    th = getattr(sim, "_th", None) or fx.theme(sim.THEME or "neon")
    inst = th["sound"]
    base = 69 + 12 * math.log2(sim.BASE_NOTE / 440.0)
    while base < 57:
        base += 12
    mixer = fx.Mix(dur)
    last, scale, n = {}, sim.SCALE, 0
    lead = 1 / 60                                        # picture of an impact is on screen from the frame before its time stamp
    for (t, k, v) in sim.events:
        t = max(0.0, t - lead)
        if k == "boom":
            mixer.fanfare(t, int(round(base)), "bell", 0.18)
            if sim.done_at and sim.done_at > 6:
                mixer.riser(sim.done_at - 2.5 - lead, 2.5)
            continue
        if k == "crack":
            mixer.crack(t, 0.25 * getattr(sim, "CRACK_VOL", 1.0), v, (v - 0.5), int(t * 1000) % 99991)
            continue
        if k == "note":
            mixer.note(t, v, getattr(sim, "NOTE_SYNTH", "piano"), 0.2 * getattr(sim, "NOTE_VOL", 1.0), (v % 12 - 6) / 12)
            continue
        if t - last.get(k, -1) < 0.045:
            continue
        last[k] = t
        idx = int(v * 24)
        m = base + scale[idx % len(scale)] + 12 * (idx // len(scale) % 3)
        while m > 96:
            m -= 12
        pan = max(-0.8, min(0.8, (v % 1) * 1.6 - 0.8))
        n += 1
        mixer.note(t, m, "bell" if k == "special" else ("kalimba" if k == "pop" else inst), 0.13, pan)
        mixer.tick(t, 0.07, pan, 1.0 + (n % 3) * 0.3, n % 17 + 1)       # contact transient
        if n % 8 == 0:
            mixer.note(t, m - 12, "marimba", 0.11, -pan)               # low body layer
        if k == "special":
            mixer.thump(t, 0.25)
    mixer.pad(int(round(base)) - 12, dur, 0.012)
    mixer.save(path, dur)


# ================================================================ run
def run(cls, out_path, dry=False, on_frame=None):
    sim = cls()
    if dry:
        while True:
            if sim.step(1 / 60) or sim.t > 120:
                break
        print(cls.__name__, "done_at", sim.done_at and round(sim.done_at, 1), "ends", round(sim.t, 1), "events", len(sim.events))
        return sim.t
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_v = out_path.with_suffix(".v.mp4")
    wav = out_path.with_suffix(".wav")
    video = fx.Video(tmp_v)
    frames = 0
    while True:
        end = False
        for _ in range(2):
            end = sim.step(1 / 60)
        video.write(sim.render_frame())
        frames += 1
        if on_frame and frames % 30 == 0:
            on_frame(min(0.99, sim.t / float(getattr(cls, "T_END", 70))))     # real progress inside one reel
        if end or sim.t > 95:
            break
    video.close()
    dur = frames / FPS
    getattr(cls, "AUDIO", make_audio)(sim, dur, wav)
    fx.mux(tmp_v, wav, out_path)
    print(cls.__name__, "rendered", round(dur, 1), "s ->", out_path.name)
    return dur
