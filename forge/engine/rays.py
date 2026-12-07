"""RAYS IN A CONTAINER: parallel rays fall into a glass vessel and are reflected by its walls (true specular reflection on a
polyline approximation of the wall, up to 60 bounces each). Nothing is scripted: every line you see is a traced ray.
Three stages - 1, 10, 100 rays (sometimes a 300 bonus) - with glowing light, bounce sparks and a final picture."""
import math
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import fx

W, H, FPS = fx.W, fx.H, fx.FPS
PENT = [0, 2, 4, 7, 9]
CX = 540.0
YTOP, Y0, YC = 520.0, 560.0, 1370.0


def pent(i, base=57):
    return base + 12 * (i // 5) + PENT[i % 5]


def boundary(v):
    """the wall as one polyline: top-left -> bottom -> top-right (open top)"""
    Wt, rb, p, form = v["Wt"], v["rb"], v["p"], v.get("form", "flare")
    if form == "bowl":                                          # round bottom, straight shoulders
        th = np.linspace(math.pi, 0, 120)
        left = np.c_[np.full(30, CX - Wt), np.linspace(YTOP, YC - Wt * 0.55, 30)]
        arc = np.c_[CX + Wt * np.cos(th), YC - Wt * 0.55 + Wt * np.sin(th) * 0.86]
        return np.vstack([left, arc[1:-1], left[::-1] * [-1, 1] + [2 * CX, 0]])
    ys = np.linspace(YTOP, YC, 160)
    u = (YC - ys) / (YC - YTOP)                                  # 1 at the rim, 0 at the bottom
    if form == "wavy":
        w = rb + (Wt - rb) * u ** 0.8 + 34 * np.sin(u * math.pi * p * 2)
    elif form == "belly":                                       # narrow neck, round belly
        w = np.interp(u, [0, 0.12, 0.35, 0.62, 0.8, 1], [rb, Wt, Wt * 0.92, rb * 1.15, rb * 1.1, Wt * 0.8])
        w = np.convolve(np.pad(w, 8, "edge"), np.ones(17) / 17, "valid")
    elif form == "facet":                                       # cut crystal: flat faces
        w = np.interp(u, [0, 0.25, 0.55, 1], [rb, Wt * 0.86, Wt * 0.62, Wt])
    else:
        w = rb + (Wt - rb) * u ** p
    left = np.c_[CX - w, ys]
    right = np.c_[CX + w[::-1], ys[::-1]]
    if form == "facet":
        bottom = np.array([[CX, YC + rb * 0.9]])
    else:
        th = np.linspace(math.pi, 0, 40)
        bottom = np.c_[CX + w[-1] * np.cos(th), YC + w[-1] * np.sin(th) * min(1.0, 110 / max(1.0, w[-1]))][1:-1]
    return np.vstack([left, bottom, right])


def half_width(poly, y):
    left = poly[: len(poly) // 2]
    k = int(np.argmin(np.abs(left[:, 1] - y)))
    return CX - left[k, 0]


def trace(poly, starts, maxlen=4200.0, maxb=60):
    a, b = poly[:-1], poly[1:]
    e = b - a
    R = len(starts)
    p = starts.copy()
    d = np.tile([0.0, 1.0], (R, 1))
    pts = [[tuple(p[i])] for i in range(R)]
    tot = np.zeros(R)
    exited = np.zeros(R, bool)
    alive = np.ones(R, bool)
    for _ in range(maxb):
        if not alive.any():
            break
        idx = np.where(alive)[0]
        P, D = p[idx], d[idx]
        # intersect P + tD with a + u e
        den = D[:, 0:1] * e[None, :, 1] - D[:, 1:2] * e[None, :, 0]
        wx, wy = a[None, :, 0] - P[:, 0:1], a[None, :, 1] - P[:, 1:2]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (wx * e[None, :, 1] - wy * e[None, :, 0]) / den
            u = (wx * D[:, 1:2] - wy * D[:, 0:1]) / den
        ok = (t > 1e-3) & (u >= -1e-6) & (u <= 1 + 1e-6) & (np.abs(den) > 1e-9)
        t = np.where(ok, t, np.inf)
        j = np.argmin(t, 1)
        tt = t[np.arange(len(idx)), j]
        hit = np.isfinite(tt)
        for q, i in enumerate(idx):
            if not hit[q]:
                pts[i].append(tuple(P[q] + D[q] * 1300.0))      # it left through the open top: keep flying
                tot[i] += 1300.0
                exited[i] = True
                alive[i] = False
                continue
            newp = P[q] + D[q] * tt[q]
            tot[i] += tt[q]
            pts[i].append(tuple(newp))
            ex, ey = e[j[q]]
            n = np.array([-ey, ex]) / math.hypot(ex, ey)
            nd = D[q] - 2 * (D[q] @ n) * n
            p[i] = newp + nd * 0.05
            d[i] = nd
            if tot[i] > maxlen:
                alive[i] = False
    return [np.array(x) for x in pts], exited


def glass(bg, poly, th):
    """the vessel: tinted body, thick glass wall with bright edges, side reflections, rim and a pool of light under it"""
    d = ImageDraw.Draw(bg, "RGBA")
    pts = [tuple(p) for p in poly]
    lo = float(poly[:, 1].max())
    wr = CX - poly[0, 0]
    for k in range(10, 0, -1):
        d.ellipse((CX - 34 * k - 60, lo + 36 - 5 * k, CX + 34 * k + 60, lo + 36 + 5 * k), fill=th["acc"] + (7,))
    d.polygon(pts, fill=(150, 190, 255, 16))
    n = len(poly)

    def off(dx):                                                # the wall moved towards the middle (+) or outwards (-)
        return [(x + dx * (1 if i < n / 2 else -1), y) for i, (x, y) in enumerate(pts)]
    d.line(off(-6), fill=(170, 205, 255, 46), width=26, joint="curve")
    d.line(off(-17), fill=(225, 240, 255, 190), width=4, joint="curve")
    d.line(pts, fill=(235, 246, 255, 235), width=4, joint="curve")
    d.line(off(9), fill=th["acc"] + (70,), width=3, joint="curve")
    q = n // 2
    for a, b, dx, al, wd in ((0.04, 0.55, 26, 90, 10), (0.62, 0.78, 26, 70, 8), (0.10, 0.40, 46, 40, 4)):
        d.line([(x + dx, y) for x, y in pts[int(a * q):int(b * q)]], fill=(255, 255, 255, al), width=wd)
        d.line([(x - dx * 0.8, y) for x, y in pts[n - int(b * q):n - int(a * q)]], fill=(255, 255, 255, al // 2), width=wd)
    d.ellipse((CX - wr - 18, YTOP - 30, CX + wr + 18, YTOP + 30), outline=(235, 246, 255, 200), width=5)
    d.ellipse((CX - wr - 4, YTOP - 19, CX + wr + 4, YTOP + 19), outline=th["acc"] + (130,), width=3)
    return bg


class _Stage:
    def __init__(self, n, poly, v, si, dur):
        w = half_width(poly, Y0)
        if n > 1:
            xs = np.linspace(CX - w + 8, CX + w - 8, n)
        else:                                                # the single ray: launch it from the spot that bounces the most
            cand = np.linspace(CX - w * 0.9, CX - w * 0.05, 60)
            tr = trace(poly, np.c_[cand, np.full(60, Y0)], maxlen=v.get("maxlen", 5200.0))[0]
            xs = cand[[max(range(60), key=lambda i: len(tr[i]))]]
        self.n = n
        self.paths, self.exit = trace(poly, np.c_[xs, np.full(n, Y0)], maxlen=v.get("maxlen", 5200.0))
        self.cum = [np.r_[0, np.cumsum(np.hypot(*np.diff(pp, axis=0).T))] for pp in self.paths]
        self.cut = [c[-2] if e else c[-1] for c, e in zip(self.cum, self.exit)]       # where it leaves the glass (or ends)
        self.sp = max(self.cut) / dur
        self.dur = dur
        hue = v.get("hue0", 0.0)
        self.cols = [tuple(int(c) for c in fx_hsv(hue + (i / n if n > 12 else i * 0.618) + 0.13 * si, v.get("sat", 0.8))) for i in range(n)]
        self.layers = [Image.new("RGB", (W, H)) for _ in range(min(4, n))]            # separate layers add up where rays cross
        self.draws = [ImageDraw.Draw(x) for x in self.layers]
        self.done = [0.0] * n
        self.k = [1] * n
        self.width = 5 if n <= 3 else (4 if n <= 12 else (2 if n <= 120 else 1))
        self.bright = 0.9 if n <= 12 else (0.55 if n <= 120 else 0.4)

    def at(self, i, dist):
        cc, pp = self.cum[i], self.paths[i]
        k = min(max(int(np.searchsorted(cc, dist, "right")) - 1, 0), len(pp) - 2)
        u = (dist - cc[k]) / max(cc[k + 1] - cc[k], 1e-6)
        return (float(pp[k, 0] * (1 - u) + pp[k + 1, 0] * u), float(pp[k, 1] * (1 - u) + pp[k + 1, 1] * u))

    def poly_between(self, i, a, b):
        cc, pp = self.cum[i], self.paths[i]
        ka, kb = int(np.searchsorted(cc, a, "right")), int(np.searchsorted(cc, b, "left"))
        return [self.at(i, a)] + [(float(x), float(y)) for x, y in pp[ka:kb]] + [self.at(i, b)]

    def advance(self, dist):
        """extend every trail to `dist` along its path; returns the wall hits made in this step"""
        hits = []
        for i in range(self.n):
            end = min(dist, self.cut[i])
            if end <= self.done[i] + 0.5:
                continue
            c = self.bright
            if self.n > 40:                                  # older bounces are dimmer: colour by age
                c *= 1.0 - 0.45 * self.done[i] / max(1.0, self.cut[i])
            self.draws[i % len(self.draws)].line(self.poly_between(i, self.done[i], end), fill=fx.shade(self.cols[i], c), width=self.width, joint="curve")
            while self.k[i] < len(self.paths[i]) - 1 and self.cum[i][self.k[i]] <= end:
                pt = self.paths[i][self.k[i]]
                hits.append((float(pt[0]), float(pt[1]), i, float(self.cum[i][self.k[i]]) / self.sp))
                self.k[i] += 1
            self.done[i] = end
        return hits

    def light(self):
        img = self.layers[0]
        for x in self.layers[1:]:
            img = ImageChops.add(img, x)
        return img


def fx_hsv(h, s):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, 1.0)
    return (r * 255, g * 255, b * 255)


DURS = {3: (13.0, 17.0, 23.0), 4: (11.0, 13.0, 17.0, 17.0)}


def render(v, out):
    th = fx.theme(v.get("theme", "space"))
    poly = boundary(v)
    counts = v["counts"]
    durs = DURS[len(counts)]
    rng = random.Random(v["hue0"])
    bg = fx.Background(th, int(v["hue0"] * 1000) + 1)
    bg.base = glass(bg.base, poly, th)
    stages = [_Stage(n, poly, v, i, durs[i]) for i, n in enumerate(counts)]
    starts, t = [], 0.6
    for st in stages:
        starts.append(t)
        t += st.dur + 0.9
    final_at, total = t + 0.1, t + 6.5
    au = fx.Mix(total)
    au.pad(38, total, 0.016)
    for si, t0 in enumerate(starts):
        au.whoosh(max(0, t0 - 0.35), 0.7, 0.13, si + 3)
        for j, m in enumerate((62, 69, 74, 78)[: 2 + si]):
            au.note(t0 + 0.06 * j, m + 2 * si, "vibes", 0.12, (j - 1.5) / 3, 0.45)
    au.riser(final_at - 2.5, 2.5, 0.08)
    au.fanfare(final_at, 62, "glass", 0.16)
    tmp, wav = out.with_suffix(".tmp.mp4"), out.with_suffix(".wav")
    vid = fx.Video(tmp)
    sparks, flashes, bins, bounces = [], [], {}, 0
    cam = fx.Camera()
    final_light = None
    shown = []
    for f in range(int(total * FPS)):
        now = f / FPS
        img = bg.frame(now)
        si = max([i for i, t0 in enumerate(starts) if t0 <= now] or [0])
        st, t0 = stages[si], starts[si]
        light = Image.new("RGB", (W, H))
        if now < final_at:
            hits = st.advance(max(0.0, now - t0) * st.sp)
            shown.append(len(hits))
            bounces += len(hits)
            keep = max(1, st.n // 24)
            for x, y, i, dt in hits:
                te = t0 + dt                                  # the exact moment this ray reaches the wall
                if i % keep == 0:
                    b = int(te * 30)
                    bins[b] = bins.get(b, 0) + 1
                    if bins[b] <= 2:
                        hh = max(0.0, min(1.0, (YC + 100 - y) / 900))
                        au.note(te, pent(int(hh * 12), 62) + 12, "glass" if i % 3 else "musicbox", 0.16 if st.n == 1 else 0.07, (x - CX) / v["Wt"] * 0.7, 0.35)
                        au.tick(te, 0.05, (x - CX) / v["Wt"] * 0.7, 1.5, i % 11 + 1)
                if st.n <= 12 or rng.random() < 60 / (len(hits) + 60) * 0.5:
                    flashes.append((x, y, now, st.cols[i]))
                    for _ in range(7 if st.n <= 12 else 2):
                        a, s_ = rng.uniform(0, 6.283), rng.uniform(80, 360)
                        sparks.append([x, y, math.cos(a) * s_, math.sin(a) * s_, 0.45, st.cols[i]])
            fade = 1.0
            if si and now - t0 < 0.9:                          # the previous set fades away under the new one
                prev = stages[si - 1].light()
                k = 1 - (now - t0) / 0.9
                light = ImageChops.add(light, prev.point(lambda q: int(q * k)))
            nxt = starts[si] + st.dur + 0.9
            light = ImageChops.add(light, st.light())
            ld = ImageDraw.Draw(light)
            dist = max(0.0, now - t0) * st.sp
            for i in range(st.n):                              # bright heads: where each ray is right now
                if st.n > 120 and i % 3:
                    continue
                end = min(dist, st.cum[i][-1])
                if dist > st.cum[i][-1] or end <= 1:
                    continue
                tail = 190 if st.n <= 12 else 80
                ld.line(st.poly_between(i, max(0.0, end - tail), end), fill=fx.mix(st.cols[i], (255, 255, 255), 0.35), width=st.width + (2 if st.n <= 12 else 0), joint="curve")
                if st.n <= 12:
                    x, y = st.at(i, end)
                    ld.ellipse((x - 10, y - 10, x + 10, y + 10), fill=(255, 255, 255))
        else:                                                   # finale: all the light together, breathing
            if final_light is None:
                final_light = stages[-1].light()
                for k_, other in zip((0.35, 0.5), stages[:2]):
                    final_light = ImageChops.add(final_light, other.light().point(lambda q: int(q * k_)))
                cam.punch(0.05, 6)
            u = now - final_at
            k = min(0.98, 0.75 + u * 0.25) + 0.08 * math.sin(u * 4)
            light = final_light.point(lambda q: int(min(255, q * k)))
            ld = ImageDraw.Draw(light)
        for x, y, t1, col in flashes:
            a = 1 - (now - t1) / 0.3
            if a > 0:
                rr = 8 + 40 * (1 - a)
                ld.ellipse((x - rr, y - rr, x + rr, y + rr), outline=fx.shade(col, a), width=3)
                ld.ellipse((x - 7 * a, y - 7 * a, x + 7 * a, y + 7 * a), fill=(255, 255, 255))
        flashes = [q for q in flashes if now - q[2] < 0.3][-90:]
        for q in sparks:
            q[0] += q[2] / FPS
            q[1] += q[3] / FPS
            q[3] += 500 / FPS
            q[4] -= 1 / FPS
            if q[4] > 0:
                ld.line((q[0] - q[2] * 0.03, q[1] - q[3] * 0.03, q[0], q[1]), fill=fx.shade(q[5], min(1.0, q[4] / 0.3)), width=3)
        sparks = [q for q in sparks if q[4] > 0][-420:]
        halo = light.reduce(8).filter(ImageFilter.GaussianBlur(2.5)).resize((W, H), Image.BILINEAR)
        img = ImageChops.add(ImageChops.add(img, halo, 0.8), light)
        img = cam.apply(img)
        _titles(ImageDraw.Draw(img, "RGBA"), th, v, counts, si, now - t0, bounces, now - final_at)
        vid.write(img)
    vid.close()
    au.save(wav, total)
    fx.mux(tmp, wav, out)
    return total


def _titles(d, th, v, counts, si, since, bounces, final):
    n = counts[si]
    if final < 0:
        pop = 1 + 0.35 * max(0.0, 1 - since / 0.3) if since >= 0 else 1
        fx.text(d, f"{n} RAY" + ("S" if n > 1 else ""), 170, int(112 * pop), maxw=W - 80)
        sub = ["WATCH ONE BEAM OF LIGHT", "NOW TEN AT ONCE", "NOW ONE HUNDRED", "BONUS: THREE HUNDRED"][si]
        fx.pill(d, sub, 295, 34, th["acc"])
    else:
        fx.text(d, "EVERY LINE IS REAL", 170, 84)
        fx.pill(d, f"{sum(counts)} RAYS  \u2022  {bounces:,} BOUNCES", 295, 38, (255, 224, 90))
    gap = 220
    x0 = W / 2 - gap * (len(counts) - 1) / 2                      # stage tracker 1 - 10 - 100
    for i, c in enumerate(counts):
        x = x0 + i * gap
        if i:
            d.line((x - gap + 56, 1640, x - 56, 1640), fill=th["acc"] + (255,) if i <= si or final >= 0 else (110, 120, 150, 255), width=6)
        on = i <= si or final >= 0
        d.ellipse((x - 54, 1586, x + 54, 1694), fill=th["acc"] + (255,) if on else (20, 22, 36, 255), outline=(255, 255, 255, 255) if i == si and final < 0 else (120, 130, 160, 255), width=6)
        d.text((x, 1640), str(c), font=fx.font(46 if c < 100 else 38), fill=(8, 10, 20) if on else (170, 175, 195), anchor="mm")
    fx.text(d, f"BOUNCES  {bounces:,}", 1766, 46)
    fx.text(d, v["name"].upper() + " GLASS", 1830, 30, (190, 200, 225), heavy=False)


# ------------------------------------------------------------------ random variants (the app never makes the same one twice)
SHAPES = [("Funnel", 360, 82, 2.2), ("Vase", 400, 110, 1.5), ("Tulip", 330, 70, 2.6), ("Goblet", 420, 95, 1.9), ("Trumpet", 380, 60, 2.9),
          ("Bell", 340, 120, 1.4), ("Flask", 300, 130, 1.7), ("Horn", 410, 75, 2.4), ("Chalice", 330, 100, 2.0), ("Urn", 390, 115, 1.6),
          ("Cup", 310, 90, 1.8), ("Jar", 350, 125, 1.3), ("Cone", 430, 55, 3.0), ("Bowl", 440, 130, 1.2), ("Lantern", 320, 85, 2.3), ("Pitcher", 370, 105, 1.7),
          ("Round Bowl", 390, 100, 1.5), ("Fish Bowl", 330, 90, 1.5), ("Wave", 380, 110, 2.0), ("Ripple", 400, 100, 3.0),
          ("Hourglass", 390, 120, 1.5), ("Potion", 350, 130, 1.5), ("Crystal", 400, 120, 1.5), ("Prism", 360, 90, 1.5)]
FORMS = {"Round Bowl": "bowl", "Fish Bowl": "bowl", "Wave": "wavy", "Ripple": "wavy", "Hourglass": "belly", "Potion": "belly", "Crystal": "facet", "Prism": "facet"}
SEQS = [[1, 10, 100], [1, 10, 100], [1, 10, 100], [1, 10, 100, 300]]


def variant(rng, shape=None, theme=None):
    name, wt, rb, p = next((s for s in SHAPES if s[0] == shape), None) or rng.choice(SHAPES)
    seq = rng.choice(SEQS)
    return dict(name=name, form=FORMS.get(name, "flare"), Wt=wt + rng.randint(-25, 25), rb=rb + rng.randint(-10, 10), p=round(p + rng.uniform(-0.25, 0.25), 2),
                counts=seq, hue0=round(rng.random(), 2), sat=rng.choice([0.65, 0.75, 0.85]), theme=theme or rng.choice(["space", "neon", "aurora", "royal", "ocean", "steel"]),
                title=f"{seq[0]} To {seq[-1]}")


def key(v):
    return f"{v['name']}:{v['Wt']}:{v['rb']}:{v['p']}:{v['counts'][0]}-{v['counts'][-1]}:{v['hue0']}"
