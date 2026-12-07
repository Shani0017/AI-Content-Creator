"""Music Balls and Piano Balls, second generation. Every note of a melody is one ball. Flight paths are the closed-form
solution of constant gravity (or constant velocity), so each ball touches its target at exactly the time the note sounds:
no slow motion, no nudging. Eleven instrument stages and fifteen piano designs share this one engine."""
import colorsys
import math
import random

from PIL import Image, ImageChops, ImageDraw

import fx
import songs
from core import W, H, FPS, Sim

G = 2600.0
DROP_Y, R = 420.0, 34.0


def hsv(h, s=0.78, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0, min(1, s)), max(0, min(1, v)))
    return (int(r * 255), int(g * 255), int(b * 255))


def schedule(name, speed=1.0, target=50.0, lead=1.8):
    """[(time, midi)] - whole passes of the melody until at least `target` seconds, each pass a little quicker"""
    bpm, mel, _ = songs.LIBRARY[name]
    t, out, k = lead, [], 0
    while t < target and k < 12:
        beat = 60.0 / (bpm * speed * (1 + 0.04 * min(k, 3)))
        for m, ln in mel:
            if m is not None:
                out.append((t, m))
            t += ln * beat
        t += beat
        k += 1
    return out


class Stage(Sim):
    SONG = "Ode To Joy"
    SPEED_MUL, TARGET = 1.0, 50.0
    TITLE, SUB = "MUSIC BALLS", "EVERY BOUNCE IS A NOTE"
    HOOK = "GUESS THE SONG!"
    COUNTER = "NOTES"
    INSTRUMENTS = ("vibes",)
    INST = None
    HUE = 0.0
    BALL = "orb"
    FLIGHT = "drop"
    TS = False

    def setup(self):
        self.sched = schedule(self.SONG, self.SPEED_MUL, self.TARGET)
        self.notes = sorted({m for _, m in self.sched})
        self.idx = {m: i for i, m in enumerate(self.notes)}
        self.total, self.played, self.nxt = len(self.sched), 0, 0
        self.press = {}
        self.NOTE_SYNTH = self.INST or self.INSTRUMENTS[self.SEED % len(self.INSTRUMENTS)]
        self.layout()

    def col(self, m, s=0.75, v=1.0):
        return hsv(self.HUE + 0.83 * self.idx[m] / max(1, len(self.notes)), s, v)

    def lit(self, m, now, dur=0.45):
        age = now - self.press.get(m, -9)
        return max(0.0, 1 - age / dur) if age >= 0 else 0.0

    def physics(self, dt):
        while self.nxt < self.total and self.sched[self.nxt][0] <= self.t + 1e-9:
            t, m = self.sched[self.nxt]
            self.events.append((t, "note", m))             # stamped with the exact beat time, not the physics step
            self.press[m] = t
            x, y = self.hit(self.nxt)
            self.burst(x, y, self.col(m), 8, 300, 0.45)
            self.on_hit(self.nxt)
            self.nxt += 1
            self.played += 1
        self.p = self.played / self.total

    def on_hit(self, i):
        pass

    def audit_missed(self):
        return sum(1 for t, _ in self.sched[self.nxt:] if t + 0.1 < self.t)

    def leftovers(self):
        return self.total - self.played

    # ---- targets: overridden by each stage
    def layout(self):
        raise NotImplementedError

    def target(self, i):
        return self.pos[self.sched[i][1]]

    def hit(self, i):
        x, y = self.target(i)
        return x, y

    # ---- flight paths: ball centre of note i at time `now` -> (x, y, alpha) or None
    def path(self, i, now):
        t, m = self.sched[i]
        x, y = self.target(i)
        y -= R
        u = now - t
        if u > 0.5:
            return None
        if self.FLIGHT == "drop":
            fall = math.sqrt(2 * (y - DROP_Y) / G)
            if u < -fall:
                return None
            if u <= 0:
                s = u + fall
                return x, DROP_Y + 0.5 * G * s * s, 1.0
            v = math.sqrt(2 * G * (y - DROP_Y)) * 0.32
            side = 1 if (i % 2) else -1
            return x + side * 170 * u, y - v * u + 0.5 * G * u * u, 1 - u / 0.5
        if self.FLIGHT == "cannon":
            T = 0.9
            if u < -T:
                return None
            sx, sy = (110.0, 1560.0) if x < W / 2 else (W - 110.0, 1560.0)
            vx, vy = (x - sx) / T, (y - sy - 0.5 * G * T * T) / T
            s = u + T
            if u <= 0:
                return sx + vx * s, sy + vy * s + 0.5 * G * s * s, 1.0
            return x + vx * u * 0.3, y - (vy + G * T) * 0.35 * u + 0.5 * G * u * u, 1 - u / 0.5
        # radial: straight flight from the centre (weightless stage)
        T = 0.8
        if u < -T:
            return None
        cx, cy = self.CENTRE
        x, y = x, y + R
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy)
        reach = (d - R) / d
        if u <= 0:
            k = (u + T) / T * reach
            return cx + dx * k, cy + dy * k, 1.0
        k = reach * (1 - 0.6 * u)
        return cx + dx * k, cy + dy * k, 1 - u / 0.5

    def balls_now(self, now):
        out = []
        lo = max(0, self.nxt - 14)
        for i in range(lo, min(self.total, self.nxt + 40)):
            p = self.path(i, now)
            if p:
                out.append((i, p))
        return out

    # ---- picture
    def draw_ball(self, img, d, x, y, col, a):
        r = R * (0.45 + 0.55 * a)
        if self.BALL == "orb":
            fx.paste_orb(img, x, y, int(r / 2) * 2, col)
        elif self.BALL == "ring":
            d.ellipse((x - r, y - r, x + r, y + r), outline=col + (int(255 * a),), width=10)
            d.ellipse((x - r * .35, y - r * .35, x + r * .35, y + r * .35), fill=(255, 255, 255, int(255 * a)))
        else:                                              # star / gem
            n, inner = (5, 0.5) if self.BALL == "star" else (3, 0.75)
            pts = [(x + (r * 1.25 if k % 2 == 0 else r * inner) * math.cos(math.pi * k / n - math.pi / 2),
                    y + (r * 1.25 if k % 2 == 0 else r * inner) * math.sin(math.pi * k / n - math.pi / 2)) for k in range(2 * n)]
            d.polygon(pts, fill=col + (int(255 * a),), outline=(255, 255, 255, int(220 * a)), width=4)

    def scene(self, img, d, light, now):
        """draw the instrument: solid parts with d, glowing parts with light"""

    def render_frame(self):
        if not hasattr(self, "_bg"):
            self._th = fx.theme(self.THEME or "neon", self.TINT)
            self._bg = fx.Background(self._th, self.SEED)
            self._conf = fx.Confetti(self.SEED)
            self._cam = fx.Camera()
        now = self.t - 1 / FPS                             # the frame being written is shown at this time
        img = self._bg.frame(now)
        d = ImageDraw.Draw(img, "RGBA")
        light = Image.new("RGB", (W, H))
        ld = ImageDraw.Draw(light)
        self.scene(img, d, ld, now)
        balls = self.balls_now(now)
        for i, (x, y, a) in balls:
            col = self.col(self.sched[i][1])
            for k in range(6, 0, -1):                      # comet trail along the true path
                p = self.path(i, now - k * 0.018)
                if p:
                    rr = R * (1 - k * 0.12) * a
                    ld.ellipse((p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr), fill=fx.shade(col, (0.5 - k * 0.07) * a))
        for q in self.parts:
            al = max(0.0, min(1.0, q[4] / 0.4))
            ld.line((q[0] - q[2] * 0.035, q[1] - q[3] * 0.035, q[0], q[1]), fill=fx.shade(q[5], al), width=max(2, int(6 * al)))
        for m, t0 in self.press.items():                   # flash at the contact point
            u = (now - t0) / 0.28
            if 0 <= u < 1:
                x, y = self.pos[m]
                rr = 24 + 90 * u
                ld.ellipse((x - rr, y - rr * .45, x + rr, y + rr * .45), outline=fx.shade(self.col(m), 1 - u), width=int(9 * (1 - u)) + 1)
        img = fx.glow(img, light, 1.35, 12)
        img = ImageChops.add(img, light)
        d = ImageDraw.Draw(img, "RGBA")
        for i, (x, y, a) in balls:
            self.draw_ball(img, d, x, y, self.col(self.sched[i][1]), a)
        self.hud(d)
        if self.done_at is not None:
            img = self._reveal(img, now)
        return img

    def hud(self, d):
        th = self._th
        fx.text(d, self.TITLE, 150, 84)
        fx.pill(d, self.SUB, 262, 34, th["acc"])
        if self.t < 3.5 and self.HOOK:
            fx.pill(d, self.HOOK, 352, 40, (255, 255, 255))
        fx.text(d, f"{self.COUNTER}  {self.played}/{self.total}", 1722, 48)
        fx.bar(d, self.p, 1762, th["acc2"], th["acc"])

    def _reveal(self, img, now):
        u = now - self.done_at
        if not self._conf.p and u < 0.4:
            self._conf.cannon(70)
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle((70, 560, W - 70, 880), radius=46, fill=(8, 8, 20, 235), outline=self._th["acc"] + (255,), width=6)
        fx.text(d, "THE SONG WAS", 650, 46, self._th["acc"], maxw=W - 200)
        fx.text(d, self.SONG.upper(), 750, 96, maxw=W - 200)
        fx.text(d, "DID YOU GUESS IT?", 835, 38, (255, 224, 90), maxw=W - 200)
        self._conf.draw(d)
        return img


def _spread(n, x0=70.0, x1=W - 70.0, maxgap=150.0):
    gap = min(maxgap, (x1 - x0) / n)
    left = (x0 + x1) / 2 - gap * n / 2
    return [left + gap * (i + 0.5) for i in range(n)], gap


# ================================================================ instrument stages
class Xylo(Stage):
    TITLE, SUB = "XYLOPHONE DROP", "BALLS BOUNCE OUT A MELODY"
    INSTRUMENTS = ("xylo", "marimba")

    def layout(self):
        xs, gap = _spread(len(self.notes), maxgap=196)
        self.w = gap * 0.82
        n = max(1, len(self.notes) - 1)
        self.len = {m: 640 - 340 * i / n for i, m in enumerate(self.notes)}
        self.pos = {m: (xs[i], 1180 - self.len[m] / 2) for i, m in enumerate(self.notes)}

    def scene(self, img, d, ld, now):
        xs = [p[0] for p in self.pos.values()]
        for ry in (1180 - 150, 1180 + 150):
            d.rounded_rectangle((min(xs) - 80, ry - 20, max(xs) + 80, ry + 20), radius=18, fill=(96, 58, 32, 255), outline=(150, 100, 60, 255), width=4)
        for m, (x, y) in self.pos.items():
            lit = self.lit(m, now)
            dip = 12 * lit * math.cos((now - self.press.get(m, 0)) * 55)
            top, bot, w = y + dip, 1180 + self.len[m] / 2 + dip, self.w / 2
            d.rounded_rectangle((x - w + 8, top + 16, x + w + 8, bot + 16), radius=20, fill=(0, 0, 0, 110))
            base = self.col(m, 0.8, 0.72 + 0.28 * lit)
            d.rounded_rectangle((x - w, top, x + w, bot), radius=20, fill=base)
            d.rounded_rectangle((x - w + 9, top + 12, x - w * 0.35, bot - 12), radius=9, fill=fx.mix(base, (255, 255, 255), 0.42))
            for ry in (1180 - 150, 1180 + 150):
                d.ellipse((x - 11, ry - 11, x + 11, ry + 11), fill=(235, 225, 200, 255), outline=(60, 40, 20, 255), width=3)
            if lit:
                ld.rounded_rectangle((x - w, top, x + w, bot), radius=20, outline=fx.shade(self.col(m), lit), width=9)


class Bricks(Stage):
    TITLE, SUB = "BRICK RAIN", "EVERY BALL BREAKS A BRICK"
    COUNTER = "BRICKS"
    INSTRUMENTS = ("piano", "synth", "marimba")
    FLOOR = 1650.0

    def layout(self):
        xs, gap = _spread(len(self.notes), 40, W - 40, 170)
        self.w = gap - 8
        self.count = {m: sum(1 for _, x in self.sched if x == m) for m in self.notes}
        self.bh = max(7.0, min(40.0, 800.0 / max(self.count.values())))
        self.left = dict(self.count)
        self.xs = {m: xs[i] for i, m in enumerate(self.notes)}
        self.pos = {m: (self.xs[m], self.FLOOR - self.count[m] * self.bh) for m in self.notes}
        seen, self.tops = {}, []
        for _, m in self.sched:                            # the height of the brick each ball will land on
            self.tops.append(self.FLOOR - (self.count[m] - seen.get(m, 0)) * self.bh)
            seen[m] = seen.get(m, 0) + 1
        self.chips = []

    def target(self, i):
        return self.xs[self.sched[i][1]], self.tops[i]

    def on_hit(self, i):
        t, m = self.sched[i]
        self.left[m] -= 1
        self.pos[m] = (self.xs[m], self.tops[i])
        self.events.append((t, "crack", self.rng.random()))
        for _ in range(8):
            self.chips.append([self.xs[m] + self.rng.uniform(-self.w / 2, self.w / 2), self.tops[i], self.rng.uniform(-320, 320),
                               self.rng.uniform(-640, -160), self.col(m), self.rng.uniform(7, 15), t])

    CRACK_VOL = 0.35

    def physics(self, dt):
        super().physics(dt)
        for c in self.chips:
            c[3] += G * dt
            c[0] += c[2] * dt
            c[1] += c[3] * dt
        self.chips = [c for c in self.chips if self.t - c[6] < 0.9]

    def scene(self, img, d, ld, now):
        d.rounded_rectangle((30, self.FLOOR, W - 30, self.FLOOR + 20), radius=10, fill=(90, 90, 130, 255))
        ld.line((30, self.FLOOR + 2, W - 30, self.FLOOR + 2), fill=self._th["acc"], width=4)
        for m in self.notes:
            x, lit = self.xs[m], self.lit(m, now, 0.2)
            for r in range(self.left[m]):
                y = self.FLOOR - (r + 1) * self.bh
                base = self.col(m, 0.78, 0.66 + 0.2 * (r % 2))
                if r == self.left[m] - 1 and lit:
                    base = fx.mix(base, (255, 255, 255), lit)
                d.rectangle((x - self.w / 2, y, x + self.w / 2, y + self.bh - 3), fill=base)
                d.line((x - self.w / 2, y + 1, x + self.w / 2, y + 1), fill=(255, 255, 255, 110), width=2)
        for c in self.chips:
            a = max(0.0, 1 - (self.t - c[6]) / 0.9)
            d.rectangle((c[0] - c[5] / 2, c[1] - c[5] / 2, c[0] + c[5] / 2, c[1] + c[5] / 2), fill=c[4] + (int(255 * a),))


class Pads(Stage):
    TITLE, SUB = "NEON PADS", "EACH PAD IS ONE NOTE"
    INSTRUMENTS = ("synth", "epiano")

    def layout(self):
        xs, gap = _spread(len(self.notes), 90, W - 90, 230)
        self.w = min(210.0, max(100.0, gap * 1.3))
        self.pos = {m: (xs[i], 820.0 + ((i * 5) % 7) * 128.0) for i, m in enumerate(self.notes)}

    def scene(self, img, d, ld, now):
        for m, (x, y) in self.pos.items():
            lit, w = self.lit(m, now, 0.4), self.w / 2
            dy = 8 * lit
            d.rounded_rectangle((x - w, y + dy, x + w, y + 46 + dy), radius=23, fill=self.col(m, 0.8, 0.25 + 0.75 * lit))
            ld.rounded_rectangle((x - w, y + dy, x + w, y + 46 + dy), radius=23, outline=fx.shade(self.col(m), 0.55 + 0.45 * lit), width=5 + int(6 * lit))
            if lit:
                ld.line((x - w, y + 66, x + w, y + 66), fill=fx.shade(self.col(m), lit * 0.8), width=6)
                d.polygon([(x - w, y), (x + w, y), (x + w * 1.7, 420), (x - w * 1.7, 420)], fill=self.col(m) + (int(34 * lit),))


class Glasses(Stage):
    TITLE, SUB = "CRYSTAL GLASSES", "EVERY GLASS SINGS A NOTE"
    INSTRUMENTS = ("glass", "musicbox")

    def layout(self):
        n = len(self.notes)
        per = (n + 1) // 2
        self.pos = {}
        for row, group in enumerate((self.notes[per:], self.notes[:per])):        # high notes on the upper shelf
            if not group:
                continue
            xs, gap = _spread(len(group), 60, W - 60, 260)
            for x, m in zip(xs, group):
                self.pos[m] = (x, 760.0 if row == 0 else 1260.0)
        self.w = min(215.0, (W - 120) / per * 0.84)

    def scene(self, img, d, ld, now):
        n = len(self.notes)
        for sy in (760.0, 1260.0):
            d.rounded_rectangle((40, sy + 250, W - 40, sy + 278), radius=10, fill=(190, 205, 240, 70), outline=(220, 235, 255, 150), width=3)
        for m, (x, y) in self.pos.items():
            lit, w = self.lit(m, now, 0.9), self.w / 2
            col = self.col(m, 0.6)
            h = 150 - 40 * self.idx[m] / n
            wob = 3 * lit * math.sin(now * 60)
            level = y + 18 + (h - 40) * 0.35
            d.chord((x - w, y - h, x + w, y + h), 0, 180, fill=(200, 225, 255, 30))
            d.chord((x - w * .86, y - h * .8, x + w * .86, y + h * .86), 14, 166, fill=col + (int(110 + 130 * lit),))
            d.arc((x - w + wob, y - h, x + w + wob, y + h), 0, 180, fill=(235, 245, 255, 230), width=5)
            d.ellipse((x - w + wob, y - 13, x + w + wob, y + 13), outline=(245, 250, 255, 240), width=4)
            d.line((x - w * .62, y + h * .35, x - w * .35, y + h * .72), fill=(255, 255, 255, 190), width=6)
            d.rectangle((x - 5, y + h, x + 5, y + 232), fill=(215, 232, 255, 130))
            d.ellipse((x - w * .6, y + 222, x + w * .6, y + 250), fill=(200, 225, 255, 60), outline=(235, 245, 255, 200), width=3)
            if lit:
                ld.ellipse((x - w + wob, y - 13, x + w + wob, y + 13), outline=fx.shade(col, lit), width=7)
                ld.arc((x - w, y - h, x + w, y + h), 0, 180, fill=fx.shade(col, lit * 0.7), width=6)


class Bells(Stage):
    TITLE, SUB = "BELL TOWER", "BALLS RING OUT THE MELODY"
    INSTRUMENTS = ("bell", "glock")

    def layout(self):
        xs, gap = _spread(len(self.notes), 50, W - 50, 200)
        n = max(1, len(self.notes) - 1)
        self.size = {m: min(gap * 0.46, 52 + 44 * (1 - i / n)) for i, m in enumerate(self.notes)}
        self.pos = {m: (xs[i], 880.0 + 520.0 * i / n if i % 2 == 0 else 880.0 + 520.0 * i / n - 90) for i, m in enumerate(self.notes)}

    def scene(self, img, d, ld, now):
        d.rounded_rectangle((20, 500, W - 20, 546), radius=14, fill=(110, 70, 42, 255), outline=(170, 120, 70, 255), width=4)
        for m, (x, y) in self.pos.items():
            s, lit = self.size[m], self.lit(m, now, 1.0)
            sw = 24 * lit * math.sin((now - self.press.get(m, 0)) * 17)
            col = self.col(m, 0.55, 0.78 + 0.22 * lit)
            d.line((x, 546, x, y), fill=(190, 180, 160, 200), width=4)
            pts = [(x - s * .45, y), (x + s * .45, y), (x + s * .62 + sw * .5, y + s * .9), (x + s * 1.05 + sw, y + s * 1.7),
                   (x - s * 1.05 + sw, y + s * 1.7), (x - s * .62 + sw * .5, y + s * .9)]
            d.polygon(pts, fill=col)
            d.polygon([(x - s * .3, y + 6), (x - s * .05, y + 6), (x - s * .35 + sw, y + s * 1.6), (x - s * .75 + sw, y + s * 1.6)], fill=(255, 255, 255, 80))
            d.rounded_rectangle((x - s * 1.12 + sw, y + s * 1.62, x + s * 1.12 + sw, y + s * 1.86), radius=8, fill=fx.shade(col, 0.72))
            d.ellipse((x + sw * 1.6 - 11, y + s * 1.8, x + sw * 1.6 + 11, y + s * 1.8 + 22), fill=(255, 224, 150, 255))
            if lit:
                ld.line(pts + pts[:1], fill=fx.shade(col, lit), width=7)


class Drums(Stage):
    TITLE, SUB = "DRUM CIRCLE", "TUNED DRUMS PLAY THE SONG"
    INSTRUMENTS = ("steel", "kalimba")

    def layout(self):
        n = len(self.notes)
        cols = 3 if n <= 9 else 4
        rows = math.ceil(n / cols)
        self.rx = (W - 80) / cols * 0.44
        self.pos = {}
        for i, m in enumerate(self.notes):
            r, c = i // cols, i % cols
            inrow = min(cols, n - r * cols)
            x = W / 2 + (c - (inrow - 1) / 2) * (W - 80) / cols
            y = 1540 - r * min(230.0, 900.0 / rows) + (36 if c % 2 else 0) - 40
            self.pos[m] = (x, y)

    def scene(self, img, d, ld, now):
        for m, (x, y) in sorted(self.pos.items(), key=lambda kv: kv[1][1]):
            lit, rx = self.lit(m, now, 0.4), self.rx
            ry, dy = rx * 0.38, 9 * lit
            col = self.col(m, 0.85, 0.85)
            d.ellipse((x - rx + 10, y + 62, x + rx + 10, y + 62 + ry * 1.7), fill=(0, 0, 0, 110))
            d.rectangle((x - rx, y, x + rx, y + 70), fill=fx.shade(col, 0.55))
            d.ellipse((x - rx, y + 70 - ry, x + rx, y + 70 + ry), fill=fx.shade(col, 0.55))
            for k in range(5):
                xx = x - rx + (k + 0.5) * rx * 2 / 5
                d.line((xx - 16, y + 16, xx + 16, y + 66), fill=(240, 220, 170, 190), width=5)
            d.ellipse((x - rx - 7, y - ry - 5 + dy, x + rx + 7, y + ry + 5 + dy), fill=(214, 220, 235, 255))
            d.ellipse((x - rx + 5, y - ry + 3 + dy, x + rx - 5, y + ry - 3 + dy), fill=fx.mix((244, 232, 205), col, 0.18 + 0.6 * lit))
            d.ellipse((x - rx * .45, y - ry * .45 + dy, x + rx * .45, y + ry * .45 + dy), outline=col + (200,), width=4)
            if lit:
                ld.ellipse((x - rx - 7, y - ry - 5 + dy, x + rx + 7, y + ry + 5 + dy), outline=fx.shade(self.col(m), lit), width=11)


class Chimes(Stage):
    TITLE, SUB = "WIND CHIMES", "TUBES RING AS THE BALLS LAND"
    INSTRUMENTS = ("glock", "vibes")

    def layout(self):
        xs, gap = _spread(len(self.notes), 70, W - 70, 180)
        self.w = min(96.0, gap * 0.62)
        n = max(1, len(self.notes) - 1)
        self.len = {m: 640 - 380 * i / n for i, m in enumerate(self.notes)}
        self.pos = {m: (xs[i], 780.0 + 90 * math.sin(i / n * math.pi)) for i, m in enumerate(self.notes)}

    def scene(self, img, d, ld, now):
        for m, (x, y) in self.pos.items():
            lit, w = self.lit(m, now, 1.2), self.w / 2
            sw = 30 * lit * math.sin((now - self.press.get(m, 0)) * 9)
            L = self.len[m]
            body = [(x - w, y), (x + w, y), (x + w + sw, y + L), (x - w + sw, y + L)]
            col = self.col(m, 0.42, 0.78 + 0.22 * lit)
            d.polygon(body, fill=col)
            d.line((x - w * .45, y + 8, x - w * .45 + sw, y + L - 8), fill=(255, 255, 255, 170), width=int(w * .35))
            d.line((x + w * .72, y + 8, x + w * .72 + sw, y + L - 8), fill=(0, 0, 0, 90), width=int(w * .3))
            d.ellipse((x - w, y - 13, x + w, y + 13), fill=fx.mix(col, (255, 255, 255), 0.5))
            d.ellipse((x - w + sw, y + L - 13, x + w + sw, y + L + 13), fill=fx.shade(col, 0.6))
            if lit:
                ld.line(body + body[:1], fill=fx.shade(self.col(m), lit), width=7)


class Strings(Stage):
    TITLE, SUB = "SKY HARP", "BALLS PLUCK THE STRINGS"
    INSTRUMENTS = ("harp", "piano")

    def layout(self):
        n = max(1, len(self.notes) - 1)
        xs, gap = _spread(len(self.notes), 80, W - 80, 160)
        self.half = max(46.0, gap * 0.72)
        self.pos = {m: (xs[i], 1480.0 - 620.0 * i / n) for i, m in enumerate(self.notes)}

    def scene(self, img, d, ld, now):
        gold = (232, 192, 100, 255)
        d.line([(44, 560), (44, 1640), (W - 44, 1640), (W - 44, 520)], fill=gold, width=26, joint="curve")
        d.arc((44, 420, W - 44, 660), 180, 360, fill=gold, width=24)
        for m, (x, y) in self.pos.items():
            lit = self.lit(m, now, 0.9)
            amp = 16 * lit * math.cos((now - self.press.get(m, 0)) * 80)
            pts = [(x - self.half + 2 * self.half * k / 12, y + amp * math.sin(math.pi * k / 12)) for k in range(13)]
            d.line((x, y, x, 1640), fill=(232, 192, 100, 70), width=3)
            for xx in (pts[0][0], pts[-1][0]):
                d.ellipse((xx - 10, y - 10, xx + 10, y + 10), fill=gold)
            d.line(pts, fill=self.col(m, 0.5), width=7)
            ld.line(pts, fill=fx.shade(self.col(m), 0.3 + 0.7 * lit), width=4 + int(8 * lit))


class Stairs(Stage):
    """one ball hopping from step to step: every hop is a gravity arc that ends exactly on the next note"""
    TITLE, SUB = "BOUNCING STAIRS", "ONE BALL PLAYS THE WHOLE SONG"
    INSTRUMENTS = ("epiano", "kalimba", "marimba")
    HG = 2200.0

    def layout(self):
        n = max(1, len(self.notes) - 1)
        xs, gap = _spread(len(self.notes), 50, W - 50, 190)
        self.w = gap - 6
        self.pos = {m: (xs[i], 1500.0 - 600.0 * i / n) for i, m in enumerate(self.notes)}

    def balls_now(self, now):
        p = self.path(0, now)
        return [(min(self.nxt, self.total - 1), p)] if p else []

    def path(self, _i, now):
        s = self.sched
        j = 0
        lo, hi = 0, len(s)
        while lo < hi:                                      # last note at or before `now`
            mid = (lo + hi) // 2
            if s[mid][0] <= now:
                lo = mid + 1
            else:
                hi = mid
        j = lo - 1
        if j >= len(s) - 1:
            x, y = self.pos[s[-1][1]]
            return x, y - R, 1.0
        if j < 0:
            t1 = s[0][0]
            x, y = self.pos[s[0][1]]
            u = max(0.0, now - (t1 - 0.75))
            return x, y - R - 0.5 * self.HG * (0.75 ** 2 - u * u), 1.0
        t0, m0 = s[j]
        t1, m1 = s[j + 1]
        (x0, y0), (x1, y1) = self.pos[m0], self.pos[m1]
        T, u = t1 - t0, now - t0
        vy = (y1 - y0 - 0.5 * self.HG * T * T) / T
        return x0 + (x1 - x0) * u / T, y0 - R + vy * u + 0.5 * self.HG * u * u, 1.0

    def scene(self, img, d, ld, now):
        for m, (x, y) in self.pos.items():
            lit, w = self.lit(m, now, 0.4), self.w / 2
            top = y + 8 * lit
            d.rectangle((x - w, top, x + w, 1660), fill=self.col(m, 0.7, 0.26 + 0.3 * lit))
            d.rectangle((x - w, top, x + w, top + 26), fill=self.col(m, 0.7, 0.8 + 0.2 * lit))
            d.rectangle((x - w, top, x - w + 8, 1660), fill=(255, 255, 255, 46))
            if lit:
                ld.rectangle((x - w, top, x + w, top + 26), outline=fx.shade(self.col(m), lit), width=9)


class Orbit(Stage):
    TITLE, SUB = "STAR RING", "COMETS HIT THE NOTES"
    INSTRUMENTS = ("vibes", "synth", "glass")
    FLIGHT = "radial"
    CENTRE = (540.0, 1030.0)

    def layout(self):
        n = len(self.notes)
        self.ang = {m: math.pi / 2 + 2 * math.pi * (i + 0.5) / n for i, m in enumerate(self.notes)}
        self.pos = {m: (540 + 450 * math.cos(a), 1030 + 450 * math.sin(a)) for m, a in self.ang.items()}
        self.span = 2 * math.pi / n

    def scene(self, img, d, ld, now):
        cx, cy = self.CENTRE
        for m, a in self.ang.items():
            lit = self.lit(m, now, 0.45)
            rr = 450 + 14 * lit
            box = (cx - rr - 34, cy - rr - 34, cx + rr + 34, cy + rr + 34)
            a0, a1 = math.degrees(a - self.span * 0.44), math.degrees(a + self.span * 0.44)
            d.arc(box, a0, a1, fill=self.col(m, 0.8, 0.4 + 0.6 * lit), width=34)
            ld.arc(box, a0, a1, fill=fx.shade(self.col(m), 0.35 + 0.65 * lit), width=8 + int(18 * lit))
        beat = max((self.lit(m, now, 0.35) for m in self.press), default=0.0)
        rr = 62 + 26 * beat
        ld.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=fx.mix(self._th["acc2"], (255, 255, 255), beat * 0.5))
        for k in (150, 280):
            d.ellipse((cx - k, cy - k, cx + k, cy + k), outline=(255, 255, 255, 22), width=3)


class Cannons(Stage):
    TITLE, SUB = "CANNON CHOIR", "TWO CANNONS PLAY THE TUNE"
    INSTRUMENTS = ("steel", "marimba", "musicbox")
    FLIGHT = "cannon"

    def layout(self):
        n = len(self.notes)
        per = (n + 1) // 2
        self.pos = {}
        for i, m in enumerate(self.notes):
            r, c = i // per, i % per
            inrow = per if r == 0 else n - per
            gap = min(270.0, (W - 160) / per)
            self.pos[m] = (W / 2 + (c - (inrow - 1) / 2) * gap, 1010.0 - r * 260 + 70 * abs(c - (inrow - 1) / 2) / max(1, per))
        self.rr = min(118.0, (W - 160) / per * 0.46)

    def scene(self, img, d, ld, now):
        for side, sx in ((1, 110.0), (-1, W - 110.0)):
            d.line((sx, 1560, sx + side * 90, 1440), fill=(120, 130, 160, 255), width=70)
            ld.ellipse((sx + side * 90 - 30, 1410, sx + side * 90 + 30, 1470), outline=self._th["acc"], width=6)
            fx.paste_orb(img, sx, 1575, 70, (90, 100, 140))
        for m, (x, y) in self.pos.items():
            lit = self.lit(m, now, 0.45)
            r = self.rr * (1 + 0.16 * lit)
            col = self.col(m, 0.75, 0.55 + 0.45 * lit)
            d.polygon([(x + r * math.cos(math.pi / 3 * k), y + r * 0.5 * math.sin(math.pi / 3 * k) + 22) for k in range(6)], fill=fx.shade(col, 0.45))
            top = [(x + r * math.cos(math.pi / 3 * k), y + r * 0.5 * math.sin(math.pi / 3 * k)) for k in range(6)]
            d.polygon(top, fill=col)
            ld.line(top + top[:1], fill=fx.shade(self.col(m), 0.4 + 0.6 * lit), width=4 + int(7 * lit))


SCENES = {
    # id: (class, file title, themes that suit it)
    "xylo": (Xylo, "Xylophone Drop - Balls Bounce Out {s}", ("sunset", "forest", "candy", "ocean", "ember")),
    "brick": (Bricks, "Falling Balls Break Every Brick - Brick Rain {s}", ("neon", "steel", "ember", "space")),
    "pads": (Pads, "Neon Pad Bounce - Balls Play {s}", ("neon", "space", "royal", "aurora")),
    "glass": (Glasses, "Crystal Glasses - Falling Balls Ring Out {s}", ("royal", "ocean", "steel", "aurora")),
    "bell": (Bells, "Bell Tower Drop - Balls Ring Out {s}", ("royal", "sunset", "space", "forest")),
    "drum": (Drums, "Drum Circle - Balls Bounce Out {s}", ("ember", "sunset", "forest", "candy")),
    "chimes": (Chimes, "Wind Chimes - Balls Ring Out {s}", ("aurora", "forest", "ocean", "steel")),
    "strings": (Strings, "Sky Harp - Balls Pluck {s}", ("royal", "aurora", "space", "sunset")),
    "stairs": (Stairs, "Bouncing Stairs - One Ball Plays {s}", ("candy", "neon", "sunset", "ocean")),
    "orbit": (Orbit, "Star Ring - Comets Play {s}", ("space", "neon", "royal", "aurora")),
    "cannon": (Cannons, "Cannon Choir - Balls Fly Into {s}", ("candy", "ember", "steel", "neon")),
}
ORDER = list(SCENES)
BALLS = ["orb", "orb", "ring", "star", "gem"]


def music(scene, song, rng, theme=None, hue=None, **attrs):
    cls = SCENES[scene][0]
    a = dict(SONG=song, SEED=rng.randint(1, 10 ** 6), THEME=theme or rng.choice(SCENES[scene][2]),
             HUE=rng.random() if hue is None else hue, BALL=rng.choice(BALLS), INST=rng.choice(cls.INSTRUMENTS))
    a.update(attrs)
    return type(f"{cls.__name__}_s", (cls,), a)


# ================================================================ pianos
SKINS = {
    # white, black, key edge, case, theme, instrument, subtitle
    "grand": dict(white=(244, 240, 230), black=(18, 18, 22), edge=(60, 54, 48), case=(14, 12, 16), felt=(170, 24, 40), theme="royal", inst="piano"),
    "neon": dict(white=(26, 30, 52), black=(6, 6, 14), edge=(0, 230, 255), case=(8, 8, 20), felt=(255, 60, 200), theme="neon", inst="synth"),
    "vintage": dict(white=(236, 214, 170), black=(52, 28, 16), edge=(110, 70, 38), case=(96, 52, 26), felt=(40, 90, 60), theme="ember", inst="epiano"),
    "toy": dict(white=None, black=(250, 250, 255), edge=(255, 255, 255), case=(230, 60, 90), felt=(255, 214, 60), theme="candy", inst="musicbox"),
    "crystal": dict(white=(190, 230, 255), black=(60, 120, 190), edge=(240, 252, 255), case=(24, 60, 96), felt=(150, 240, 255), theme="ocean", inst="glass"),
}
LAYOUTS = ("classic", "concert", "fan")
PIANOS = [f"{lay}-{skin}" for lay in LAYOUTS for skin in SKINS]
_NAMES = {"grand": "GRAND PIANO", "neon": "NEON PIANO", "vintage": "VINTAGE PIANO", "toy": "TOY PIANO", "crystal": "CRYSTAL PIANO"}
WHITE_PC = {0, 2, 4, 5, 7, 9, 11}


class Piano(Stage):
    SKIN, LAYOUT = "grand", "classic"
    SUB = "CAN YOU GUESS THE SONG?"
    HOOK = "TURN YOUR SOUND ON"

    def layout(self):
        sk = SKINS[self.SKIN]
        self.TITLE = _NAMES[self.SKIN]
        self.NOTE_SYNTH = sk["inst"]
        lo, hi = min(self.notes), max(self.notes)
        while lo % 12 not in WHITE_PC:
            lo -= 1
        while hi % 12 not in WHITE_PC:
            hi += 1
        while sum(1 for m in range(lo, hi + 1) if m % 12 in WHITE_PC) < 12:        # never a tiny keyboard
            lo -= 1
            while lo % 12 not in WHITE_PC:
                lo -= 1
            hi += 1
            while hi % 12 not in WHITE_PC:
                hi += 1
        whites = [m for m in range(lo, hi + 1) if m % 12 in WHITE_PC]
        n = len(whites)
        self.keys, self.pos = [], {}
        spans = [(m, i, i + 1, False) for i, m in enumerate(whites)]
        for i, m in enumerate(whites[:-1]):
            if m + 1 not in whites:
                spans.append((m + 1, i + 0.68, i + 1.32, True))
        for m, a, b, black in spans:
            depth = 0.62 if black else 1.0
            u0, u1 = a / n, b / n
            quad = [self._pt(u0, 0), self._pt((u0 + u1) / 2, 0), self._pt(u1, 0), self._pt(u1, depth), self._pt((u0 + u1) / 2, depth), self._pt(u0, depth)]
            self.keys.append((m, black, quad))
            self.pos[m] = self._pt((u0 + u1) / 2, 0.06 if black else 0.74)

    def _pt(self, u, v):
        """keyboard coordinates (u across, v towards the player) -> screen"""
        if self.LAYOUT == "classic":
            return (24 + u * (W - 48), 1180 + v * 430)
        if self.LAYOUT == "concert":                       # seen from the front in perspective
            wid = 780 + 280 * v
            return (W / 2 + (u - 0.5) * wid, 1170 + v * 420)
        a = (u - 0.5) * 0.98                               # fan: keys on an arc
        r = 1120 - v * 400
        return (W / 2 + r * math.sin(a), 2110 - r * math.cos(a))

    def col(self, m, s=0.75, v=1.0):
        return hsv(self.HUE + (m % 12) / 12.0, s, v)

    def scene(self, img, d, ld, now):
        sk = SKINS[self.SKIN]
        edge = [self._pt(k / 20, 0) for k in range(21)]
        front = [self._pt(k / 20, 1) for k in range(21)]
        case = [(x, y - 70) for x, y in edge] + [(x, y + 60) for x, y in front[::-1]]
        d.polygon([(x + 0, y + 22) for x, y in case], fill=(0, 0, 0, 120))
        d.polygon(case, fill=sk["case"] + (255,))
        d.line([(x, y - 70) for x, y in edge], fill=(255, 255, 255, 90), width=5)
        d.line([(x, y - 14) for x, y in edge], fill=sk["felt"] + (255,), width=18)
        if self.SKIN in ("neon", "crystal"):
            ld.line([(x, y - 14) for x, y in edge], fill=sk["felt"], width=6)
        if self.SKIN == "grand":                            # stage spotlights
            for x in (220, 860):
                d.polygon([(x - 24, 380), (x + 24, 380), (W / 2 + (x - W / 2) * 0.5 + 220, 1180), (W / 2 + (x - W / 2) * 0.5 - 220, 1180)], fill=(255, 240, 200, 13))
        for black_pass in (False, True):
            for m, black, q in self.keys:
                if black != black_pass:
                    continue
                lit = self.lit(m, now, 0.4)
                age = now - self.press.get(m, -9)
                dy = 10 if 0 <= age < 0.12 else 0
                pts = [(x, y + dy) for x, y in q]
                base = sk["black"] if black else (sk["white"] or hsv((m % 12) / 12.0, 0.55, 0.95))
                d.polygon(pts, fill=fx.mix(base, self.col(m), lit * 0.85) + (255,))
                d.line(pts + pts[:1], fill=sk["edge"] + (255,), width=3)
                if not black:
                    d.line((pts[5], pts[4], pts[3]), fill=fx.shade(base, 0.6) + (255,), width=12)
                else:
                    d.line((pts[1][0], pts[1][1] + 10, pts[4][0], pts[4][1] - 14), fill=(255, 255, 255, 60), width=6)
                if self.SKIN in ("neon", "crystal"):
                    ld.line(pts + pts[:1], fill=fx.shade(sk["edge"], 0.28 + 0.72 * lit), width=2)
                if lit:
                    ld.line(pts + pts[:1], fill=fx.shade(self.col(m), lit), width=8)
                    x = (pts[0][0] + pts[2][0]) / 2
                    w = abs(pts[2][0] - pts[0][0]) / 2
                    d.polygon([(x - w, pts[1][1]), (x + w, pts[1][1]), (x + w * 0.5, pts[1][1] - 520), (x - w * 0.5, pts[1][1] - 520)], fill=self.col(m) + (int(46 * lit),))
        for i in range(self.nxt, min(self.total, self.nxt + 3)):                 # landing guide
            x, y = self.pos[self.sched[i][1]]
            if self.sched[i][0] - now < 0.7:
                for yy in range(int(DROP_Y), int(y - R), 46):
                    d.line((x, yy, x, yy + 18), fill=(255, 255, 255, 34), width=3)


def piano(name, design, rng, **attrs):
    lay, skin = design.split("-")
    a = dict(SONG=name, SEED=rng.randint(1, 10 ** 6), LAYOUT=lay, SKIN=skin, THEME=SKINS[skin]["theme"], HUE=rng.random(),
             BALL=rng.choice(["orb", "orb", "ring", "gem"]))
    a.update(attrs)
    return type("PianoStage", (Piano,), a)


# ================================================================ sound
def make_audio(sim, dur, path):
    m = fx.Mix(dur)
    for t, k, v in sim.events:
        if k == "note":
            pan = (sim.idx[v] / max(1, len(sim.notes) - 1) - 0.5) * 1.1
            m.note(t, v, sim.NOTE_SYNTH, 0.24, pan, 0.28)
            m.tick(t, 0.035, pan, 1.4, int(v))
            if v >= 72:                                    # warm octave below under high notes
                m.note(t, v - 12, "epiano", 0.05, -pan, 0.2)
        elif k == "crack":
            m.crack(t, 0.25 * getattr(sim, "CRACK_VOL", 1.0), v, v - 0.5, int(t * 997) % 9973)
        elif k == "boom":
            root = sim.sched[-1][1] % 12 + 48              # the melody's last note is its home note
            for j, iv in enumerate((0, 7, 12, 19, 24)):
                m.note(t + 0.25 + 0.07 * j, root + iv, "vibes", 0.1, (j - 2) / 3, 0.5)
            m.whoosh(t, 0.6, 0.08)
    last = sim.sched[-1][1] % 12 + 36
    m.pad(last, dur, 0.007)
    m.save(path, dur)


Stage.AUDIO = staticmethod(make_audio)
