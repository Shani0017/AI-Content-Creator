"""Country Battle, second generation: the same honest rules as sims_g.ShootingBattle (every bullet that touches an enemy costs 1 HP,
nothing is chosen in advance), four arenas, and a new picture: glossy flag balls, glowing bullets, knockout feed, final duel, winner show."""
import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw

import fx
import sims_g
from core import W, H, reflect
from sims_g import NAMES, TEAMCOL

ARENAS = {
    # sides: 0 = circle. apothem shrinks from r0. pillars: static bumpers that also stop bullets (they sink when the walls reach them)
    "ring": dict(title="COUNTRY WAR", sides=0, r0=480.0, pillars=0),
    "hexagon": dict(title="HEXAGON WAR", sides=6, r0=445.0, pillars=0),
    "square": dict(title="BOX WAR", sides=4, r0=455.0, pillars=0),
    "pillars": dict(title="PILLAR WAR", sides=0, r0=480.0, pillars=3),
}
PILLAR_AT, PILLAR_R = 215.0, 52.0
_ball_cache = {}
LEFT = {"MY": 0.0, "SG": 0.0, "US": 0.0, "CN": 0.0, "PH": 0.02}


def flag_sphere(code, r):
    """flag on a glossy sphere with a rim in the team colour"""
    k = (code, int(r))
    if k not in _ball_cache:
        s = int(r) * 2
        S = s * 3
        x0 = int(S * LEFT.get(code, .25))                      # flags with a canton or emblem on the left are cropped from the left
        f = sims_g.flag_img(code, int(S * 1.5), S).crop((x0, 0, x0 + S, S))
        a = np.array(f, float)
        yy, xx = np.mgrid[0:S, 0:S]
        nx, ny = (xx - S / 2 + .5) / (S / 2), (yy - S / 2 + .5) / (S / 2)
        rr = nx * nx + ny * ny
        nz = np.sqrt(np.clip(1 - rr, 0, 1))
        light = np.clip(-0.4 * nx - 0.55 * ny + 0.73 * nz, 0, 1)
        a *= (0.52 + 0.62 * light)[..., None]
        a += (np.clip(1 - ((nx + .36) ** 2 + (ny + .46) ** 2) / .09, 0, 1) ** 2 * 150)[..., None]
        rim = rr > 0.84
        a[rim] = np.array(sims_g.TEAMCOL[code], float) * 0.5 + 125
        a[rr > 0.97] = (12, 12, 20)
        im = np.dstack([np.clip(a, 0, 255), np.where(rr <= 1, 255, 0)]).astype(np.uint8)
        _ball_cache[k] = Image.fromarray(im, "RGBA").resize((s, s), Image.LANCZOS)
    return _ball_cache[k]


def crown(d, cx, y, s):
    pts = [(-1, 0), (-1.15, -.85), (-.55, -.35), (0, -1.1), (.55, -.35), (1.15, -.85), (1, 0)]
    d.polygon([(cx + px * s, y + py * s) for px, py in pts], fill=(255, 206, 52), outline=(120, 80, 0), width=5)
    d.rectangle((cx - s, y + 4, cx + s, y + s * .28), fill=(255, 190, 30), outline=(120, 80, 0), width=4)
    for px, py in ((-1.15, -.85), (0, -1.1), (1.15, -.85)):
        d.ellipse((cx + px * s - 11, y + py * s - 11, cx + px * s + 11, y + py * s + 11), fill=(255, 250, 220))


class Battle(sims_g.ShootingBattle):
    ARENA = "ring"
    THEME = "steel"
    HOOK = "WHICH COUNTRY SURVIVES?"
    RB = 46
    CY = 990
    SHRINK, SHRINK_AT, RMIN = 5.0, 20.0, 165.0
    FIRE = 1.0

    def setup(self):
        A = ARENAS[self.ARENA]
        self.TITLE = A["title"]
        self.R0 = A["r0"]
        n = A["sides"]
        self.normals = [(math.cos(2 * math.pi * k / n - math.pi / 2), math.sin(2 * math.pi * k / n - math.pi / 2)) for k in range(n)] if n else []
        self.pillars = [(self.CX + PILLAR_AT * math.cos(a), self.CY + PILLAR_AT * math.sin(a), PILLAR_R)
                        for a in (-math.pi / 2, math.pi / 6, 5 * math.pi / 6)][:A["pillars"]]
        self.HP = 22 if len(self.TEAMS) >= 16 else (26 if len(self.TEAMS) >= 11 else 30)   # fewer countries need more health to last a minute
        super().setup()
        for b in self.balls:                                  # nobody starts inside a pillar
            self._pillars_push(b)
        self.stray = []                                       # floating "-1" numbers
        self.duel_at = None
        self.kos = []                                         # (t, x, y, team)

    # ---------------------------------------------------------- physics
    def _wall(self, b, r):
        """keep the ball inside; returns True when it bounced"""
        walls = []
        if self.normals:
            for nx, ny in self.normals:
                over = (b[0] - self.CX) * nx + (b[1] - self.CY) * ny - (self.R - r)
                if over > 0:
                    walls.append((nx, ny, over))
        else:
            dx, dy = b[0] - self.CX, b[1] - self.CY
            dd = math.hypot(dx, dy) or 1e-9
            if dd > self.R - r:
                walls.append((dx / dd, dy / dd, dd - (self.R - r)))
        hit = False
        for nx, ny, over in walls:
            b[0] -= nx * over
            b[1] -= ny * over
            if b[2] * nx + b[3] * ny > 0:
                b[2], b[3] = reflect(b[2], b[3], nx, ny)
                da = self.rng.uniform(-0.2, 0.2)
                c, sn = math.cos(da), math.sin(da)
                b[2], b[3] = b[2] * c - b[3] * sn, b[2] * sn + b[3] * c
                if b[2] * nx + b[3] * ny > 0:
                    b[2], b[3] = reflect(b[2], b[3], nx, ny)
                hit = True
        return hit

    def _pillars_push(self, b):
        for px, py, pr in self.pillars:
            dx, dy = b[0] - px, b[1] - py
            dd = math.hypot(dx, dy) or 1e-9
            if dd < pr + self.RB:
                nx, ny = dx / dd, dy / dd
                b[0], b[1] = px + nx * (pr + self.RB), py + ny * (pr + self.RB)
                if b[2] * nx + b[3] * ny < 0:
                    b[2], b[3] = reflect(b[2], b[3], nx, ny)

    def _outside(self, x, y):
        if self.normals:
            return any((x - self.CX) * nx + (y - self.CY) * ny > self.R for nx, ny in self.normals)
        return math.hypot(x - self.CX, y - self.CY) > self.R

    def physics(self, dt):
        if self.winner is not None:
            self.shots = []
            return
        nal = sum(1 for b in self.balls if b[6])
        if self.t > self.SHRINK_AT:
            self.R = max(self.RMIN, self.R - (self.SHRINK if nal > 3 else self.SHRINK * 3) * dt)
        if self.pillars and self.R < PILLAR_AT + PILLAR_R + 2 * self.RB:
            for px, py, pr in self.pillars:
                self.burst(px, py, (190, 205, 255), 22, 300, 0.7)
            self.pillars = []
            self.ev("down")
        r = self.RB
        bl = [b for b in self.balls if b[6]]
        for b in bl:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[7] = max(0.0, b[7] - dt)
            self._wall(b, r)
            self._pillars_push(b)
            tgt = self.nearest(b)                               # turret turns toward the nearest enemy, fires on cooldown
            if tgt is not None:
                want = math.atan2(tgt[1] - b[1], tgt[0] - b[0])
                diff = (want - b[8] + math.pi) % (2 * math.pi) - math.pi
                b[8] += max(-6.0 * dt, min(6.0 * dt, diff))
                b[9] -= dt
                if b[9] <= 0 and abs(diff) < 0.35:
                    b[9] = self.FIRE * self.rng.uniform(0.8, 1.2)
                    a = b[8] + self.rng.uniform(-self.SPREAD, self.SPREAD)
                    mx, my = b[0] + math.cos(a) * (r + 30), b[1] + math.sin(a) * (r + 30)
                    self.shots.append([mx, my, math.cos(a) * self.BSPEED, math.sin(a) * self.BSPEED, b[4], 2.0])
                    self.muzzle.append([mx, my, 0.09, b[4]])
                    self.ev("pop", (b[4] * 0.17) % 1)
        for i in range(len(bl)):                                # ball contacts: bounce only
            a = bl[i]
            for j in range(i + 1, len(bl)):
                b = bl[j]
                dx, dy = b[0] - a[0], b[1] - a[1]
                dd = math.hypot(dx, dy)
                if dd >= 2 * r or dd == 0:
                    continue
                nx, ny = dx / dd, dy / dd
                ov = (2 * r - dd) / 2
                a[0] -= nx * ov; a[1] -= ny * ov; b[0] += nx * ov; b[1] += ny * ov
                rel = (a[2] - b[2]) * nx + (a[3] - b[3]) * ny
                if rel > 0:
                    a[2] -= rel * nx; a[3] -= rel * ny; b[2] += rel * nx; b[3] += rel * ny
                    for q in (a, b):
                        s = math.hypot(q[2], q[3]) or 1
                        q[2], q[3] = q[2] / s * self.SPEED, q[3] / s * self.SPEED
        keep = []
        for s in self.shots:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[5] -= dt
            hit = None
            for b in self.balls:
                if b[6] and b[4] != s[4] and (s[0] - b[0]) ** 2 + (s[1] - b[1]) ** 2 < (r + 9) ** 2:
                    hit = b
                    break
            if hit is not None:
                hit[5] -= 1
                hit[7] = 0.12
                self.burst(s[0], s[1], TEAMCOL[self.TEAMS[s[4]]], 6, 300, 0.3)
                self.stray.append([hit[0] + self.rng.uniform(-20, 20), hit[1] - r, self.t])
                self.ev("hit", (hit[4] * 0.11) % 1)
                if hit[5] <= 0:
                    hit[6] = False
                    self.removed += 1
                    k = self.balls[s[4]]
                    k[10] += 1
                    if k[6]:
                        k[5] = min(self.HP, k[5] + self.HEAL)
                    self.feed.append((self.t, s[4], hit[4]))
                    self.kos.append((self.t, hit[0], hit[1], hit[4]))
                    self.burst(hit[0], hit[1], TEAMCOL[self.TEAMS[hit[4]]], 40, 560, 1.0)
                    self.burst(hit[0], hit[1], (255, 255, 255), 16, 340, 0.55)
                    self.ev("ko", 0.6)
                continue
            if any((s[0] - px) ** 2 + (s[1] - py) ** 2 < (pr + 7) ** 2 for px, py, pr in self.pillars):
                self.burst(s[0], s[1], (180, 200, 255), 3, 160, 0.2)
                continue
            if self._outside(s[0], s[1]) or s[5] <= 0:
                self.burst(s[0], s[1], TEAMCOL[self.TEAMS[s[4]]], 3, 120, 0.2)
                continue
            keep.append(s)
        self.shots = keep
        for m in self.muzzle:
            m[2] -= dt
        self.muzzle = [m for m in self.muzzle if m[2] > 0]
        self.stray = [q for q in self.stray if self.t - q[2] < 0.5]
        alive = [b for b in self.balls if b[6]]
        if len(alive) == 2 and self.duel_at is None:
            self.duel_at = self.t
            self.ev("duel")
        if len(alive) <= 1 and self.winner is None:
            self.winner = alive[0][4] if alive else -1
        self.p = 1.0 if self.winner is not None else min(0.999, self.removed / max(1, self.total - 1))

    # ---------------------------------------------------------- picture
    def _shape(self, R):
        if not self.normals:
            return None
        n = len(self.normals)
        rv = R / math.cos(math.pi / n)
        return [(self.CX + rv * math.cos(2 * math.pi * k / n - math.pi / 2 + math.pi / n), self.CY + rv * math.sin(2 * math.pi * k / n - math.pi / 2 + math.pi / n)) for k in range(n)]

    def _arena(self, d, R, fill=None, outline=None, width=1):
        pts = self._shape(R)
        if pts:
            if fill:
                d.polygon(pts, fill=fill)
            if outline:
                d.line(pts + pts[:2], fill=outline, width=width, joint="curve")
        else:
            d.ellipse((self.CX - R, self.CY - R, self.CX + R, self.CY + R), fill=fill, outline=outline, width=width)

    def render_frame(self):
        if not hasattr(self, "_bg"):
            self._th = fx.theme(self.THEME)
            self._bg = fx.Background(self._th, self.SEED)
            self._cam = fx.Camera()
            self._conf = fx.Confetti(self.SEED)
            self._seen = 0
        for t, k, v in self.events[self._seen:]:
            if k == "ko":
                self._cam.punch(0.035, 14)
            elif k in ("boom", "duel"):
                self._cam.punch(0.06, 18)
        self._seen = len(self.events)
        th, r = self._th, self.RB
        img = self._bg.frame(self.t)
        d = ImageDraw.Draw(img, "RGBA")
        self._arena(d, self.R + 2, fill=(4, 6, 16, 175))
        for k in (0.75, 0.5, 0.25):
            self._arena(d, self.R * k, outline=th["acc"] + (24,), width=2)
        light = Image.new("RGB", (W, H))
        ld = ImageDraw.Draw(light)
        danger = self.t > self.SHRINK_AT and self.R > self.RMIN
        edge = fx.mix(th["acc"], (255, 60, 70), 0.55 + 0.45 * math.sin(self.t * 8)) if danger else th["acc"]
        self._arena(ld, self.R + 7, outline=edge, width=12)
        for px, py, pr in self.pillars:
            d.ellipse((px - pr + 8, py - pr + 16, px + pr + 8, py + pr + 16), fill=(0, 0, 0, 110))
            fx.paste_orb(img, px, py, pr, (96, 110, 150))
            ld.ellipse((px - pr - 2, py - pr - 2, px + pr + 2, py + pr + 2), outline=th["acc2"], width=4)
        for s in self.shots:
            col = TEAMCOL[self.TEAMS[s[4]]]
            for k, (w, a) in enumerate(((5, .35), (9, .65), (12, 1.0))):
                ld.line((s[0] - s[2] * 0.075 * (1 - k / 3), s[1] - s[3] * 0.075 * (1 - k / 3), s[0], s[1]), fill=fx.shade(col, a), width=w)
            ld.ellipse((s[0] - 6, s[1] - 6, s[0] + 6, s[1] + 6), fill=(255, 255, 240))
        for m in self.muzzle:
            k = m[2] / 0.09
            ld.ellipse((m[0] - 28 * k, m[1] - 28 * k, m[0] + 28 * k, m[1] + 28 * k), fill=fx.mix(TEAMCOL[self.TEAMS[m[3]]], (255, 255, 255), 0.6))
        for t0, x, y, team in self.kos:                             # knockout shockwave
            u = (self.t - t0) / 0.7
            if u < 1:
                rr = 40 + 260 * u
                ld.ellipse((x - rr, y - rr, x + rr, y + rr), outline=fx.shade(TEAMCOL[self.TEAMS[team]], 1 - u), width=int(18 * (1 - u)) + 1)
        self.rings = [x for x in self.rings if self.t - x[2] < 0.3]
        for q in self.parts:
            a = max(0.0, min(1.0, q[4] / 0.4))
            ld.line((q[0] - q[2] * 0.035, q[1] - q[3] * 0.035, q[0], q[1]), fill=fx.shade(q[5], a), width=max(2, int(6 * a)))
        alive = [b for b in self.balls if b[6]]
        for b in alive:
            d.ellipse((b[0] - r + 8, b[1] - r + 18, b[0] + r + 8, b[1] + r + 18), fill=(0, 0, 0, 120))
        for b in alive:
            col = TEAMCOL[self.TEAMS[b[4]]]
            a = b[8]
            ex, ey = b[0] + math.cos(a) * (r + 26), b[1] + math.sin(a) * (r + 26)
            d.line((b[0], b[1], ex, ey), fill=(16, 16, 24), width=24)
            d.line((b[0], b[1], ex, ey), fill=fx.mix(col, (150, 155, 175), 0.6), width=14)
            sp = flag_sphere(self.TEAMS[b[4]], r)
            img.paste(sp, (int(b[0] - r), int(b[1] - r)), sp)
            if b[7] > 0:
                d.ellipse((b[0] - r, b[1] - r, b[0] + r, b[1] + r), fill=(255, 255, 255, int(170 * b[7] / 0.12)))
            frac = max(0.0, b[5] / self.HP)                         # health arc around the ball
            hc = (70, 235, 120) if frac > .5 else ((255, 200, 50) if frac > .25 else (255, 60, 60))
            box = (b[0] - r - 9, b[1] - r - 9, b[0] + r + 9, b[1] + r + 9)
            d.arc(box, -90, 270, fill=(0, 0, 0, 150), width=8)
            d.arc(box, -90, -90 + 360 * frac, fill=hc, width=8)
        for x, y, t0 in self.stray:
            u = (self.t - t0) / 0.5
            d.text((x, y - 46 * u), "-1", font=fx.font(30), fill=(255, 120, 120, int(255 * (1 - u))), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, int(200 * (1 - u))))
        img = fx.glow(img, light, 1.5, 12)
        img = ImageChops.add(img, light)
        d = ImageDraw.Draw(img, "RGBA")                        # names go over the glowing wall
        if 1 < len(alive) <= 5:
            for b in alive:
                fx.text(d, NAMES[self.TEAMS[b[4]]], min(1470, b[1] + r + 34), 28, cx=min(W - 110, max(110, b[0])), maxw=200)
        # final duel: the camera moves in on the last two
        want, tx, ty = 1.0, W / 2, H / 2
        if len(alive) == 2 and self.winner is None:
            gap = math.hypot(alive[0][0] - alive[1][0], alive[0][1] - alive[1][1])
            want = max(1.0, min(1.3, 620 / (gap + 200)))
            tx, ty = (alive[0][0] + alive[1][0]) / 2, (alive[0][1] + alive[1][1]) / 2
        self._cam.zoom += (want - self._cam.zoom) * 0.08
        self._cam.cx += (tx - self._cam.cx) * 0.1
        self._cam.cy += (ty - self._cam.cy) * 0.1
        img = self._cam.apply(img)
        d = ImageDraw.Draw(img, "RGBA")
        self._hud2(d, img, alive)
        if self.done_at is not None and self.winner is not None and self.winner >= 0:
            img = self._winner_show(img)
        return img

    def _feed(self, d, img):
        for k, (t, ki, vi) in enumerate(self.feed[-3:][::-1]):
            al = max(0.35, 1 - (self.t - t) / 7)
            y = 372 + k * 52
            slide = max(0.0, 1 - (self.t - t) / 0.25) * 300
            a, b = NAMES[self.TEAMS[ki]], NAMES[self.TEAMS[vi]]
            f, fm = fx.font(28), fx.font(22)
            wa, wm, wb = d.textlength(a, font=f), d.textlength("KNOCKED OUT", font=fm), d.textlength(b, font=f)
            total = wa + wm + wb + 120
            x = W / 2 - total / 2 + slide
            d.rounded_rectangle((x - 16, y - 23, x + total + 16, y + 23), radius=23, fill=(6, 8, 18, int(190 * al)))
            fa, fb = flag_sphere(self.TEAMS[ki], 18), flag_sphere(self.TEAMS[vi], 18)
            img.paste(fa, (int(x), y - 18), fa)
            d.text((x + 44, y), a, font=f, fill=(255, 255, 255, int(255 * al)), anchor="lm")
            d.text((x + 58 + wa, y), "KNOCKED OUT", font=fm, fill=(255, 80, 90, int(255 * al)), anchor="lm")
            img.paste(fb, (int(x + 70 + wa + wm), y - 18), fb)
            d.text((x + 114 + wa + wm, y), b, font=f, fill=(170, 174, 190, int(255 * al)), anchor="lm")

    def _hud2(self, d, img, alive):
        th = self._th
        d.rectangle((0, 0, W, 322), fill=(4, 6, 14, 150))
        d.rectangle((0, 1496, W, H), fill=(4, 6, 14, 175))
        fx.text(d, self.TITLE, 130, 92)
        duel = len(alive) == 2 and self.winner is None
        if duel:
            a, b = (self.TEAMS[q[4]] for q in alive)
            pulse = 1 + 0.06 * math.sin(self.t * 9)
            fx.text(d, "FINAL DUEL", 232, int(60 * pulse), (255, 90, 90))
            for side, q, code in ((-1, alive[0], a), (1, alive[1], b)):
                cx = W / 2 + side * 270
                sp = flag_sphere(code, 40)
                img.paste(sp, (int(cx - side * 170 - 40), 348), sp)
                fx.text(d, NAMES[code], 366, 38, cx=cx, maxw=250)
                fx.bar(d, max(0, q[5]) / self.HP, 400, (255, 90, 60), (90, 240, 130), x0=cx - 130, x1=cx + 130, h=22)
            fx.text(d, "VS", 385, 52, (255, 220, 80))
        else:
            fx.pill(d, f"{len(alive)} COUNTRIES LEFT" if len(alive) > 1 else "WE HAVE A WINNER", 232, 44, th["acc"])
            self._feed(d, img)
        if self.t < 3.0:
            fx.pill(d, self.HOOK, 1000, 52, (255, 255, 255))
        if self.t > self.SHRINK_AT and self.t < self.SHRINK_AT + 2.5:
            fx.pill(d, "THE WALLS ARE CLOSING", 520, 36, (255, 80, 90), (255, 255, 255))
        n = len(self.TEAMS)
        cols = min(8, n)
        cw = (W - 40) / cols
        lead = max((b[10] for b in self.balls), default=0)
        for t, code in enumerate(self.TEAMS):
            q = self.balls[t]
            inrow = min(cols, n - (t // cols) * cols)
            x = W / 2 + ((t % cols) - (inrow - 1) / 2) * cw
            y = (1558 if n > cols else 1640) + (t // cols) * 156
            sp = flag_sphere(code, 36)
            if not q[6]:
                g = sp.convert("LA").convert("RGBA")
                sp = Image.blend(g, Image.new("RGBA", g.size, (8, 8, 14, 0)), 0.45)
            img.paste(sp, (int(x - 36), int(y - 36)), sp)
            fx.text(d, NAMES[code], y + 56, 21, fill=(240, 240, 248) if q[6] else (100, 102, 115), cx=x, maxw=cw - 8)
            if q[10]:
                fx.text(d, f"{q[10]} KO", y + 86, 21, fill=(255, 214, 80) if q[10] == lead else (170, 160, 130), cx=x, maxw=cw - 8)
            if q[6]:
                d.rounded_rectangle((x - 30, y + 38, x - 30 + 60 * max(0, q[5]) / self.HP, y + 43), radius=2, fill=(80, 230, 130))
            else:
                d.line((x - 26, y - 26, x + 26, y + 26), fill=(235, 60, 70), width=8)

    def _winner_show(self, img):
        u = self.t - self.done_at
        code = self.TEAMS[self.winner]
        col = TEAMCOL[code]
        if not self._conf.p and u < 0.5:
            self._conf.cannon(120)
        d = ImageDraw.Draw(img, "RGBA")
        d.rectangle((0, 322, W, 1496), fill=(5, 6, 16, int(225 * min(1, u / 0.3))))
        for i in range(16):
            a = i * math.pi / 8 + u * 0.5
            d.polygon([(540, 880), (540 + 640 * math.cos(a), 880 + 560 * math.sin(a)), (540 + 640 * math.cos(a + .16), 880 + 560 * math.sin(a + .16))], fill=col + (46,))
        k = min(1.0, u / 0.35)
        rad = int(190 * (0.35 + 0.65 * k) + 18 * math.sin(math.pi * k))
        sp = flag_sphere(code, 190).resize((rad * 2, rad * 2), Image.BILINEAR)
        img.paste(sp, (540 - rad, 880 - rad), sp)
        crown(d, 540, 880 - rad - 6, 105)
        fx.text(d, NAMES[code], 1170, 130, maxw=W - 120)
        fx.text(d, "WINS THE WAR!", 1290, 66, (255, 220, 80))
        q = self.balls[self.winner]
        fx.text(d, f"{q[10]} KNOCKOUTS  •  {max(0, q[5])} HP LEFT", 1368, 38, (255, 150, 150))
        fx.pill(d, "COMMENT YOUR COUNTRY", 1440, 42, (255, 255, 255))
        self._conf.draw(d)
        return img


def make_audio(sim, dur, path):
    m = fx.Mix(dur)
    last = {}
    n = 0
    minor = [0, 3, 5, 7, 10]
    lead = 1 / 60
    for t, k, v in sim.events:
        t = max(0.0, t - lead)
        pan = (v % 1) * 1.4 - 0.7
        if k == "pop":
            if t - last.get(k, -1) > 0.05:
                last[k] = t
                n += 1
                m.laser(t, 0.05, 700 + 130 * (n % 7), pan)
        elif k == "hit":
            if t - last.get(k, -1) > 0.04:
                last[k] = t
                n += 1
                m.tick(t, 0.12, pan, 0.8, n % 13 + 1)
                m.note(t, 57 + minor[int(v * 24) % 5] + 12 * (n % 2), "marimba", 0.09, pan)
        elif k == "ko":
            m.crack(t, 0.4, 0.3, pan, n + 7)
            m.thump(t, 0.5, 55)
            for j, p in enumerate((81, 76, 72, 69)):
                m.note(t + 0.07 * j, p, "bell", 0.11, pan, 0.35)
        elif k == "duel":
            m.whoosh(t, 0.9, 0.2)
            m.thump(t, 0.7, 42)
            end = sim.done_at or dur
            beat = t + 0.4
            while beat < end - 0.3:                              # heartbeat during the final duel
                m.thump(beat, 0.3, 48)
                m.thump(beat + 0.22, 0.2, 44)
                beat += max(0.5, 0.9 - 0.03 * (beat - t))
        elif k == "down":
            m.crack(t, 0.5, 0.1, 0, 5)
            m.thump(t, 0.5, 40)
        elif k == "boom":
            m.riser(max(0, t - 2.0), 2.0, 0.07)
            m.fanfare(t, 60, "steel", 0.2)
            for j, p in enumerate((67, 67, 67, 72)):             # little victory call
                m.note(t + 1.1 + 0.18 * j, p + 12, "synth", 0.16, 0, 0.3)
    m.pad(45, dur, 0.014)
    beat, i = 0.5, 0
    while beat < (sim.done_at or dur):                           # soft war drum
        m.note(beat, 38 if i % 4 else 33, "drum", 0.13 if i % 4 else 0.2, 0, 0.12)
        beat += 0.5 if beat > 30 else 0.66
        i += 1
    m.save(path, dur)


Battle.AUDIO = staticmethod(make_audio)


def make(teams, seed, arena, theme):
    return type("Battle_" + arena, (Battle,), {"TEAMS": teams, "SEED": seed, "ARENA": arena, "THEME": theme})
