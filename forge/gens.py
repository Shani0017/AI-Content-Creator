"""The four content generators. Each takes (params, out_dir, progress) and returns a list of finished video paths."""
import json
import random
import re
import time
from pathlib import Path

from . import families, history, llm, paths, renderer, settings

SAFE = re.compile(r'[\\/:*?"<>|]')


def _name(s):
    return SAFE.sub("", s).strip()[:110] or "video"


def _out(out_dir: Path, title: str, ext=".mp4") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / (_name(title) + ext)
    k = 2
    from . import publisher
    used = publisher.posted()                          # a deleted video's name stays taken if it was already published
    while p.exists() or f"{out_dir.name}/{p.name}" in used:
        p = out_dir / f"{_name(title)} ({k}){ext}"
        k += 1
    return p


# ------------------------------------------------------------------ ideas: one video each, nothing twice in a batch
_BATCH: dict = {}                                       # all rows of one "Several ideas at once" press share what they already used


def _used(params) -> set:
    return _BATCH.setdefault(params["batch"], set()) if params.get("batch") else set()


def _ideas(text, count, commas=False) -> list:
    """one box may hold a list: new lines, ';' or '1. 2.' numbering (and commas, when several reels were asked)"""
    parts = [x.strip(" \t,.-*\u2022") for x in re.split(r"[\n;]+|(?:^|\s)\d{1,2}[.)]\s+", str(text or ""))]
    parts = [x for x in parts if x]
    if commas and count > 1 and len(parts) == 1:
        parts = [x.strip() for x in parts[0].split(",") if x.strip()]
    return parts


def _note(progress, text):
    getattr(progress, "note", lambda s: None)(text)      # shown on the job card


def _item(progress, label, fn, retry_stalled=True):
    """one video of a batch: a failure is recorded on the job card (type + message + which video) and the batch carries on.
    A stalled render (ffmpeg stopped by the watchdog) is tried once more."""
    from . import ff
    for attempt in (1, 2):
        try:
            return fn()
        except ff.Stalled as e:
            if retry_stalled and attempt == 1:
                _note(progress, f"{label}: render stalled, trying once more")
                continue
            err = e
            break
        except Exception as e:
            err = e
            break
    getattr(progress, "fail", lambda l, e: None)(label, err)
    return None


def _leftover(progress, ideas, count):
    if len(ideas) > count:
        _note(progress, f"Not made (only {count} reel(s) asked): {'; '.join(ideas[count:])}")


def _named(text, names):
    """the longest of `names` that the text mentions as whole words, or None"""
    norm = lambda s: " " + re.sub(r"[^a-z0-9]+", " ", s.lower()).strip() + " "
    return max((n for n in names if norm(n) in norm(text)), key=len, default=None)


def _squash(s):
    """letters and digits only, unicode-folded (smart quotes, dashes, non-breaking / zero-width spaces, case all vanish)"""
    import unicodedata
    return re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower())


def _exact_name(idea, names):
    """the name an idea IS (ignoring case, spacing, punctuation, bullets, numbering, a trailing plural 's'), or the longest name it mentions; else None"""
    key = _squash(re.sub(r"^\s*\d{1,2}[.)]\s+", "", str(idea)))
    for n in names:
        if key and key in (_squash(n), _squash(n) + "s", _squash(n) + "es"):
            return n
    return _named(idea, names) or _named(_ascii(idea), names)


def _ascii(s):
    import unicodedata
    return re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", unicodedata.normalize("NFKD", str(s)).replace("\u00a0", " "))


def _unused(options, used, key):
    return [o for o in options if (key, o) not in used] or list(options)


# ------------------------------------------------------------------ catalog for the UI
def catalog():
    import sims_a, sims_b, sims_c, sims_d, sims_e, sims_f, songs, stage
    balls = []
    for mod in (sims_a, sims_b, sims_c, sims_d, sims_e, sims_f):
        for cls in getattr(mod, "BATCH_" + mod.__name__[-1].upper()):
            balls.append({"id": f"{mod.__name__}.{cls.__name__}", "name": getattr(cls, "TITLE", cls.__name__).title(), "sub": getattr(cls, "SUB", "")})
    return {
        "balls": balls,
        "songs": songs.NAMES,
        "scenes": [{"id": k, "name": v[0].TITLE.title()} for k, v in stage.SCENES.items()],
        "math_families": [f.__name__[2:] for f in families.FAMILIES],
        "themes": list(renderer.THEMES),
        "ray_shapes": [x[0] for x in __import__("rays").SHAPES],
        "lineups": list(LINEUPS),
        "piano_songs": songs.NAMES,
        "story_series": json.loads((Path(__file__).with_name("story_series.json")).read_text(encoding="utf-8")),
    }


# ------------------------------------------------------------------ balls
def _pick_sims(hint: str, pool: list) -> list:
    """rank the simulations by how well their name / one-line description matches the reference text"""
    import re
    syn = {"orb": "ball", "orbs": "ball", "pearl": "ball", "sphere": "ball", "bouncing": "bounce", "bounces": "bounce", "bouncy": "bounce",
           "marbles": "marble", "balls": "ball", "dominoes": "domino", "pendulums": "pendulum", "pegs": "peg", "bricks": "brick",
           "swirl": "swirl", "spiral": "spiral", "hexagon": "hexagon", "circle": "circle", "ring": "ring", "rings": "ring", "gravity": "gravity",
           "orbit": "orbit", "magnet": "magnet", "sand": "sand", "sort": "sort", "wave": "wave", "balls": "ball", "bubbles": "bubble", "heart": "heart"}
    toks = {syn.get(t, t) for t in re.findall(r"[a-z]+", hint.lower()) if len(t) > 2}
    scored = []
    for cls in pool:
        text = f"{cls.__name__} {getattr(cls, 'TITLE', '')} {getattr(cls, 'SUB', '')}".lower()
        words = {syn.get(t, t) for t in re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text))}
        score = len(toks & words) + (2 if "bounce" in toks and ("bounc" in text) else 0) + (1 if "ball" in toks and "ball" in text else 0)
        if "bounce" in toks and words & {"circle", "hexagon", "ring", "walls", "wall", "inside"}:
            score += 3                                                    # bouncing inside a shape is the closest look
        if re.search(r"xylo|piano|music|melody|note", text) and not re.search(r"music|song|piano|xylo|melody|tune", hint.lower()):
            score -= 4                                                    # musical scenes only when the reference is musical
        if re.search(r"letters|word|smiley|heart|sunset|sort|string|rose|mandala|epicycle", text) and score < 5:
            score -= 2
        scored.append((score, cls))
    scored.sort(key=lambda x: -x[0])
    return [c for sc, c in scored if sc > 0]


BALL_HOOKS = ["WAIT FOR 100%", "CAN IT CLEAR EVERYTHING?", "WATCH TILL THE LAST ONE", "HOW LONG WILL IT TAKE?", "THE ENDING IS SO CLEAN", "TURN YOUR SOUND ON"]


def balls(params, out_dir, progress):
    import importlib
    import audit2, core, fx
    import sims_a, sims_b, sims_c, sims_d, sims_e, sims_f  # noqa: F401
    count = int(params.get("count", 1))
    chosen = params.get("sims") or []
    pool = []
    for mod in ("sims_a", "sims_b", "sims_c", "sims_d", "sims_e", "sims_f"):
        m = importlib.import_module(mod)
        for cls in getattr(m, "BATCH_" + mod[-1].upper()):
            if not chosen or f"{mod}.{cls.__name__}" in chosen:
                pool.append(cls)
    rng = random.Random(params.get("seed") or time.time())
    used, batch, hint = _used(params), params.get("batch"), params.get("hint") or ""
    ideas = [] if chosen else _ideas(hint, count, True) if batch else [x for x in [hint] if x]
    _leftover(progress, ideas, count)
    names = {c.__name__: c for c in pool}
    auto = [n for n in names if n != "MarbleRun"] or list(names)
    titles = {getattr(c, "TITLE", c.__name__).title(): c for c in pool}
    out = []
    for k in range(count):
        idea = ideas[k % len(ideas)] if ideas else ""
        exact = titles.get(_exact_name(idea, list(titles)) or "") if idea else None      # an idea that names a simulation always gets that one
        hit = exact or (next((c for c in _pick_sims(idea, pool) if ("sim", c.__name__) not in used), None) if idea else None)
        if hit:
            cls = hit
        elif chosen:
            cls = pool[k % len(pool)]
        else:                                           # least recently used simulation: batches and later runs do not repeat
            cls = names[history.rotate("balls", _unused(auto, used, "sim"), rng)]
        seen_before = set(used)
        used.add(("sim", cls.__name__))
        if idea and batch:
            made = getattr(cls, "TITLE", cls.__name__).title()
            again = " (named twice, so the same simulation again)" if exact and ("sim", cls.__name__) in seen_before else ""
            _note(progress, f"'{idea[:60]}': " + ((f"simulation {made}{again}" if exact else f"no simulation has this name, the closest match is {made}") if hit
                                                  else f"no simulation matches this idea, made {made} instead"))
        theme = history.rotate("balls_theme", fx.THEME_NAMES, rng)

        def make(k=k, cls=cls, theme=theme):
            for _ in range(12):
                seed = rng.randint(1, 10 ** 6)
                attrs = {"SEED": seed, "THEME": theme, "HOOK": rng.choice(BALL_HOOKS)}
                if params.get("bg"):
                    attrs["TINT"] = tuple(int(v) for v in params["bg"])
                C = type(cls.__name__ + "_s", (cls,), attrs)
                progress((k + 0.1) / count, f"Checking physics ({cls.__name__})")
                name, length, issues, _ = audit2.audit(C)
                if not issues:
                    break
            else:
                _note(progress, f"{cls.__name__} failed the physics check, one reel was skipped")
                return None
            title = f"{getattr(cls, 'TITLE', cls.__name__).title()} - Satisfying ASMR #shorts"
            p = _out(out_dir, title)
            progress((k + 0.3) / count, f"Rendering {p.stem}")
            core.run(C, p, on_frame=lambda f, k=k: progress((k + 0.3 + 0.7 * f) / count))
            return p
        p = _item(progress, f"video {k + 1}/{count} ({getattr(cls, 'TITLE', cls.__name__).title()})", make)
        if p:
            out.append(p)
        progress((k + 1) / count, f"Finished {k + 1}/{count}")
    return out


# ------------------------------------------------------------------ music
def music(params, out_dir, progress):
    import audit2, core, songs as lib, stage
    count = int(params.get("count", 1))
    songs = [x for x in (params.get("songs") or []) if x in lib.LIBRARY] or lib.NAMES
    scenes = [x for x in (params.get("scenes") or []) if x in stage.SCENES]
    used, batch = _used(params), params.get("batch")
    hint = f"{params.get('topic') or ''} {(params.get('style') or {}).get('hook') or ''}".strip()
    ideas = _ideas(params.get("topic"), count, True) if batch else [x for x in [hint] if x]
    _leftover(progress, ideas, count)
    rng = random.Random(params.get("seed") or time.time())
    out = []
    for k in range(count):
        idea = ideas[k % len(ideas)] if ideas else ""
        named = _named(idea, songs)
        rest = idea.lower().replace((named or " ").lower(), " ")   # "Jingle Bells" is a song, not a request for the bell stage
        asked = None                                      # the idea names an instrument: use that stage ("balls" alone does not count)
        if not scenes:
            asked = next((sc for key, sc in (("xylophone", "xylo"), ("drum", "drum"), ("bell", "bell"), ("glass", "glass"), ("brick", "brick"),
                         ("harp", "strings"), ("chime", "chimes"), ("stair", "stairs"), ("cannon", "cannon"), ("orbit", "orbit"), ("neon", "pads"))
                          if key in rest), None)
        # stage and song rotate separately, least recently used first
        kind = asked or history.rotate("music_scene", _unused(scenes or stage.ORDER, used, "scene"), rng)
        song = named or history.rotate("music_song", _unused(songs, used, "song"), rng)
        if idea and batch:
            _note(progress, f"'{idea[:60]}': {stage.SCENES[kind][0].TITLE.title()}" + ("" if asked else " (no instrument named)") +
                  f", song {song}" + ("" if named else " (no song in the library named)") +
                  (". Same look as an earlier reel because you named it again" if ("scene", kind) in used else ""))
        used.update({("scene", kind), ("song", song)})
        hue = float(params["hue"]) if params.get("hue") is not None else None
        attrs = {}
        if params.get("duration"):
            attrs["TARGET"] = float(min(60, max(20, params["duration"])))
        if params.get("pace") in ("fast", "slow"):
            attrs["SPEED_MUL"] = 1.18 if params["pace"] == "fast" else 0.84
        if params.get("bg"):
            attrs["TINT"] = tuple(int(v) for v in params["bg"])
        def make(k=k, kind=kind, song=song, attrs=attrs, hue=hue):
            C = stage.music(kind, song, rng, hue=hue, **attrs)
            progress((k + 0.1) / count, f"Checking timing ({song})")
            issues = [x for x in audit2.audit(C)[2] if not (("TARGET" in attrs or "SPEED_MUL" in attrs) and x.startswith("length"))]
            if issues:
                raise RuntimeError(f"{song}: " + ", ".join(issues))
            p = _out(out_dir, stage.SCENES[kind][1].format(s=song) + " - Satisfying ASMR #shorts")
            progress((k + 0.3) / count, f"Rendering {song}")
            core.run(C, p, on_frame=lambda f, k=k: progress((k + 0.3 + 0.7 * f) / count))
            return p
        p = _item(progress, f"video {k + 1}/{count} ({song})", make)
        if p:
            out.append(p)
        progress((k + 1) / count, f"Finished {k + 1}/{count}")
    return out


# ------------------------------------------------------------------ look (different every time)
def _look(params, rng, k=0):
    """-> (theme, style). theme 'auto' (default) = a new palette and layout for every video; a named theme keeps that palette but still varies the layout"""
    name = params.get("theme", "auto")
    if params.get("palette"):
        th = renderer.theme_from_palette([tuple(c) for c in params["palette"]])
    elif name in renderer.THEMES:
        th = renderer.THEMES[name]
    else:
        th = renderer.random_theme(rng)
    return th, renderer.random_style(rng)


# ------------------------------------------------------------------ math
def _ai_spec(d):
    """LLM problem -> renderer spec (steps are plain lines)"""
    working = d.get("working") or []
    steps = d.get("steps") or []
    beats = [dict(say=d["question"], steps=steps[:1]),
             dict(say=d.get("trap") or "Most people get this wrong.", stamp=("WRONG", "#ff5c8a"), steps=[])]
    for k, w in enumerate(working[:3]):
        beats.append(dict(say=w, steps=[steps[k + 1]] if k + 1 < len(steps) else []))
    beats.append(dict(say=f"The answer is {d['answer']}.", answer=str(d["answer"]), steps=[]))
    beats.append(dict(say="Follow for more brain teasers."))
    return dict(title=d.get("title", "Brain Teaser"), subtitle=d.get("subtitle", ""), tags=["WORD PROBLEM", "PUZZLE"], beats=beats,
                headline=d.get("headline") or d.get("title") or "Brain Teaser")


FAMILY_WORDS = {                                        # words that point to a built-in puzzle family
    "batball": "price cost algebra money bat", "lily": "doubl exponential growth lily", "widgets": "machine factory rate", "avgspeed": "speed driv road average",
    "handshake": "handshake counting party people", "percent": "percent percentage price money shopping", "fence": "fence post", "frog": "frog snail climb",
    "work": "work teamwork together", "water": "water weight watermelon", "clock": "clock angle time", "allbut": "farm sheep animal farmer",
    "socks": "sock colour color", "wheat": "grain rice chess exponential", "discount": "discount coupon sale shopping money", "race": "race running runner",
    "age": "age father son family", "missing": "dollar hotel money", "fly": "train fly speed distance", "logs": "stack sum pattern", "pizza": "pizza cut slice",
    "birthday": "birthday probability chance odds", "monty": "monty door probability chance game odds"}


def _families_for(idea: str) -> list:
    """built-in families that match the idea, best first (empty = we have nothing about it)"""
    toks = re.findall(r"[a-z]+", idea.lower())
    hit = lambda w: any(t in (w, w + "s", w + "es", w + "ing") or (len(w) > 4 and t.startswith(w)) for t in toks)
    score = {f: sum(hit(w) for w in words.split()) for f, words in FAMILY_WORDS.items()}
    return ["f_" + f for f in sorted(score, key=lambda f: -score[f]) if score[f]]


def _themed_math(themes, count, source, pool, used, progress) -> list:
    """one puzzle per idea: a built-in one about it (checked) and / or one written by the AI. Anything else is a substitute and is said so"""
    specs, ai_down = [], False

    def builtin(families):
        for f in families:
            if ("math", f) not in used:
                x = next((x for x in pool if x["family"] == f and x not in specs), None)
                if x:
                    return x

    def ai(theme):
        nonlocal ai_down
        if ai_down or source == "templates":
            return None
        progress(0.02, f"Asking the AI for a puzzle about {theme[:40]}")
        try:
            for d in llm.math_problems(1, theme):
                x = _ai_spec(d)
                if ("q", history.sig(x["beats"][0]["say"])) in used or history.sig(x["beats"][0]["say"]) in history.seen("math"):
                    continue
                if ("title", x["title"]) in used:
                    x["title"] = theme.title()[:40]
                return x
        except Exception as e:
            ai_down = True
            _note(progress, f"AI model not available: {str(e)[:100]}")

    for k in range(count):
        theme = themes[k % len(themes)]
        tries = [lambda: builtin(_families_for(theme)), lambda: ai(theme)]
        if source == "ai" or (source == "mixed" and k % 2):
            tries.reverse()
        x, how = tries[0]() or tries[1](), ""
        if x:
            how = "built-in puzzle" if "family" in x else "written by your AI model"
        else:
            x = builtin(dict.fromkeys(p["family"] for p in pool)) or next((p for p in pool if p not in specs), None)
            why = ("the AI model was not available" if ai_down else "AI puzzles are turned off for this video" if source == "templates" else "the AI could not write a checked puzzle")
            how = f"no {'unused ' if _families_for(theme) else ''}built-in puzzle about this and {why}, so a different built-in puzzle was made"
        if not x:
            break
        specs.append(x)
        used.update({("math", x.get("family")), ("title", x["title"]), ("q", history.sig(x["beats"][0]["say"]))})
        _note(progress, f"'{theme[:60]}': {x['title']} ({how})")
    return specs


def math(params, out_dir, progress):
    count = int(params.get("count", 1))
    source = params.get("source", "templates")          # templates | ai | mixed
    rng = random.Random(params.get("seed") or time.time())
    done = history.seen("math")
    specs = []
    used = _used(params)
    themes = _ideas(params.get("topic"), count, not params.get("hint"))   # a reference link's topic is one sentence
    if params.get("batch"):
        _leftover(progress, themes, count)
    if themes:
        pool = [x for x in families.all_specs(230) if history.sig(x["beats"][0]["say"]) not in done
                and (not params.get("families") or x["family"][2:] in params["families"])]
        rng.shuffle(pool)
        specs = _themed_math(themes, count, source, pool, used, progress)
    if not themes and source in ("templates", "mixed"):
        allspecs = families.all_specs(230)
        fam = params.get("families")
        if fam:
            allspecs = [x for x in allspecs if x["family"][2:] in fam]
        fresh = [x for x in allspecs if history.sig(x["beats"][0]["say"]) not in done]
        rng.shuffle(fresh)
        by = {}                                          # spread over families so a batch is not five versions of one puzzle
        for x in fresh:
            by.setdefault(x["family"], []).append(x)
        order = []
        while any(by.values()):
            for f_ in rng.sample(list(by), len(by)):
                if by[f_]:
                    order.append(by[f_].pop(0))
        want = count if source == "templates" else (count + 1) // 2
        order.sort(key=lambda x: ("math", x["family"]) in used)   # families another row of this batch used go last
        specs += order[:want]
        used.update(("math", x["family"]) for x in specs)
    if not themes and source in ("ai", "mixed"):
        progress(0.02, "Asking the AI for problems")
        try:
            for d in llm.math_problems(count - len(specs) + 2, params.get("topic", "")):
                sp_ = _ai_spec(d)
                sg = history.sig(sp_["beats"][0]["say"])
                if sg in done or any(history.sig(x["beats"][0]["say"]) == sg for x in specs):
                    continue                              # this one was already made
                specs.append(sp_)
                if len(specs) >= count:
                    break
        except Exception as e:
            _note(progress, f"AI model not available: {str(e)[:100]}. Built-in puzzles used instead")
        if len(specs) < count:                            # AI answers failed the double-check: top up with templates not made yet
            rest = [x for x in families.all_specs(230) if history.sig(x["beats"][0]["say"]) not in done and x not in specs]
            rng.shuffle(rest)
            progress(0.03, f"AI gave {len(specs)} checked problems - adding {count - len(specs)} template ones")
            specs += rest[:count - len(specs)]
    if len(specs) < count:
        progress(0.04, f"Only {len(specs)} new puzzles were left - every other one was already made")
    out = []
    for k, sp in enumerate(specs[:count]):
        theme, style = _look(params, rng, k)
        sp = dict(sp, style=style)
        p = _out(out_dir, (sp.get("headline") or sp["title"]) + " #shorts")
        if _item(progress, f"video {k + 1}/{len(specs[:count])} ({sp['title']})",
                 lambda: renderer.render(sp, p, theme=theme, voice=params.get("voice"), bpm=rng.randint(80, 112), key=rng.randint(0, 11),
                                         progress=lambda f, m, k=k: progress((k + f) / max(1, len(specs[:count])), f"{k + 1}/{len(specs[:count])} - {m}")) or True):
            history.add("math", history.sig(sp["beats"][0]["say"]))
            out.append(p)
    return out


# ------------------------------------------------------------------ story / explainer (also used for reference imitation)
def story(params, out_dir, progress):
    rng = random.Random(params.get("seed") or time.time())
    count = int(params.get("count", 1))
    topics = params.get("topics") or [params.get("topic") or "a surprising fact most people do not know"]
    topics = [x for t in topics for x in (_ideas(t, count) or [t])]
    if params.get("batch"):
        _leftover(progress, topics, count)
    used = _used(params)
    style = params.get("style") or {}
    done = history.seen("story")
    titles = [t for key, t in used if key == "head"]
    out = []
    for k in range(count):
        topic = topics[k % len(topics)]
        progress(k / count, f"Writing the script ({topic})")
        beats_n = int(params.get("beats") or max(4, min(9, round((params.get("duration") or 36) / 6))))
        def script(topic=topic, beats_n=beats_n):
            for attempt in range(4):                      # a script whose headline or opening was already made is rewritten from a new angle
                d = llm.story_script(topic, style, beats=beats_n, avoid=titles, temperature=min(1.1, 0.8 + 0.1 * attempt))
                head = d.get("headline") or d.get("title") or topic
                sg = history.sig(head + " " + (d["beats"][0]["say"] if d.get("beats") else ""))
                h_sig = history.sig(head)
                if sg not in done and h_sig not in done:
                    break
                titles.append(head)
            return d, sg, h_sig
        got = _item(progress, f"video {k + 1}/{count} (script for '{topic[:40]}')", script, retry_stalled=False)
        if not got:
            continue
        d, sg, h_sig = got
        theme, st = _look(params, rng, k)
        beats = []
        for b in d["beats"]:
            beats.append(dict(say=b["say"], cards=[b["key"]] if b.get("key") else None, steps=[x for x in (b.get("bullets") or [])][:3]))
        beats[-1]["cta"] = False
        beats.append(dict(say="Follow for more.", cta=True))
        title, head = d.get("title") or "Did You Know", d.get("headline") or d.get("title") or topic
        if ("title", title.lower()) in used:             # the AI gave two videos the same on-screen title: show the topic instead
            title = topic[:40]
        if ("head", head) in used:
            head = topic
        used.update({("title", title.lower()), ("head", head)})
        _note(progress, f"'{topic[:60]}': {head[:70]}")
        sp = dict(title=title, subtitle=d.get("subtitle", ""), tags=["STORY", "FACTS"], beats=beats, cta_tag="WATCH TILL THE END",
                  hook_tag="LISTEN CLOSELY", style=st)
        p = _out(out_dir, head + " #shorts")
        if not _item(progress, f"video {k + 1}/{count} ({head[:40]})",
                     lambda: renderer.render(sp, p, theme=theme, voice=params.get("voice"), bpm=rng.randint(80, 112), key=rng.randint(0, 11),
                                             progress=lambda f, m, k=k: progress((k + f) / count, f"{k + 1}/{count} - {m}")) or True):
            continue
        history.add("story", sg, h_sig)
        titles.append(head)
        out.append(p)
    return out



# ------------------------------------------------------------------ rays (rays bouncing inside a vessel: 1 -> 100 rays)
def rays(params, out_dir, progress):
    import rays as R
    count = int(params.get("count", 1))
    shapes = params.get("shapes") or []
    rng = random.Random(params.get("seed") or time.time())
    done = history.seen("rays")
    used, names = _used(params), [x[0] for x in R.SHAPES]
    ideas = _ideas(params.get("idea"), count, True)
    _leftover(progress, ideas, count)
    out = []
    for k in range(count):
        idea = ideas[k % len(ideas)] if ideas else ""
        asked = _named(idea, names)
        fixed = asked or (None if shapes else history.rotate("rays_shape", _unused(names, used, "shape"), rng))
        if idea:
            _note(progress, f"'{idea[:60]}': " + (f"{asked} vessel" if asked else f"no vessel of that name, made {fixed} instead"))
        used.add(("shape", fixed))
        for _ in range(50):
            shape = fixed or rng.choice(shapes)
            v = R.variant(rng, shape, history.rotate("rays_theme", ["space", "neon", "aurora", "royal", "ocean", "steel"], rng))
            if R.key(v) not in done:
                break
        title = f"Rays Bouncing In A {v['name']} {v['title']} - Satisfying ASMR #shorts"
        p = _out(out_dir, title)
        progress((k + 0.1) / count, f"Tracing rays ({v['name']}, {v['title']})")
        if _item(progress, f"video {k + 1}/{count} ({v['name']})", lambda: R.render(v, p) or True):
            history.add("rays", R.key(v))
            done.add(R.key(v))
            out.append(p)
        progress((k + 1) / count, f"Finished {k + 1}/{count}")
    return out


# ------------------------------------------------------------------ country battle (flag balls shoot it out, last country standing)
LINEUPS = {
    "world": ["MY", "ID", "PH", "TH", "VN", "SG", "BR", "US", "JP", "IN", "KR", "CN", "FR", "DE", "ES", "AR"],
    "asia": ["MY", "ID", "PH", "TH", "VN", "SG", "JP", "KR", "CN", "IN", "PK"],
    "sea": ["MY", "ID", "PH", "TH", "VN", "SG", "JP", "KR"],
    "football": ["BR", "AR", "FR", "DE", "ES", "IT", "US", "JP", "KR", "NG", "MY", "ID"],
}
BATTLE_TITLES = {
    "world": ["16 Countries Go To War Only One Survives", "Country War - Which Flag Survives", "Country Ball War - Comment Your Country",
              "16 Flags Shoot It Out - Who Wins", "World War Of Flags - Last Country Standing"],
    "asia": ["Asian Country War - Last Country Standing", "Which Asian Country Wins The War", "Malaysia vs Indonesia vs All Of Asia - Country War",
             "Asian Flag War - Comment Your Country"],
    "sea": ["Malaysia vs Indonesia vs Philippines vs Thailand - Country War", "Southeast Asia War - Who Wins", "SEA Country War - Who Survives",
            "Malaysia Indonesia Philippines - Flag War"],
    "football": ["Football Nations War - Brazil vs Argentina vs The World", "Which Football Nation Wins The War",
                 "World Cup Country War - Last Flag Standing", "Football Countries Shoot It Out - Comment Your Team"],
}


COUNTRY_NAMES = {"MY": "malaysia", "ID": "indonesia", "PH": "philippines", "TH": "thailand", "VN": "vietnam", "SG": "singapore", "BR": "brazil",
                 "US": "usa", "JP": "japan", "IN": "india", "KR": "korea", "CN": "china", "FR": "france", "DE": "germany", "ES": "spain",
                 "AR": "argentina", "PK": "pakistan", "IT": "italy", "NG": "nigeria"}


def _lineup_for(idea: str):
    """line-up named by the idea, or the smallest one holding every country it names; None if we have none"""
    low = idea.lower()
    for pattern, kind in ((r"football|soccer|world cup", "football"), (r"south ?-?east|\bsea\b|asean", "sea"), (r"asia", "asia"), (r"world|global", "world")):
        if re.search(pattern, low):
            return kind
    named = {code for code, n in COUNTRY_NAMES.items() if re.search(rf"\b{n}", low)}
    if not named:
        return None
    if named <= {"MY", "ID", "PH", "TH", "VN", "SG"}:
        return "sea"
    return next((k for k in ("asia", "football", "world") if named <= set(LINEUPS[k])), None)


def battle(params, out_dir, progress):
    import audit2, battle, core, fx
    count = int(params.get("count", 1))
    kinds = params.get("lineups") or list(LINEUPS)
    rng = random.Random(params.get("seed") or time.time())
    used = history.seen("battle")
    batch_used = _used(params)
    ideas = _ideas(params.get("idea"), count, True)
    _leftover(progress, ideas, count)
    out = []
    for k in range(count):
        idea = ideas[k % len(ideas)] if ideas else ""
        asked = _lineup_for(idea)
        kind = asked or (_unused(kinds, batch_used, "lineup")[0] if params.get("batch") else kinds[k % len(kinds)])
        batch_used.add(("lineup", kind))
        if idea:
            _note(progress, f"'{idea[:60]}': " + (f"{kind} line-up (all its countries fight)" if asked else f"no such line-up, made the {kind} one instead"))
        teams = LINEUPS[kind][:]
        rng.shuffle(teams)
        arena = history.rotate("battle_arena", list(battle.ARENAS), rng)
        theme = history.rotate("battle_theme", fx.THEME_NAMES, rng)
        for _ in range(30):                              # re-rolled only when the physics audit fails (length / collisions), never for who wins
            C = battle.make(teams, rng.randint(1, 10 ** 6), arena, theme)
            progress((k + 0.1) / count, f"Checking the battle ({kind})")
            name, length, issues, _ = audit2.audit(C)
            if not issues:
                break
        else:
            _note(progress, "A battle failed the physics check, one reel was skipped")
            continue
        pool = [t for t in BATTLE_TITLES[kind] if history.sig(t) not in used] or [f"{rng.choice(BATTLE_TITLES[kind])} {rng.randint(2, 99)}"]
        title = rng.choice(pool)
        def make(k=k, C=C, title=title):
            p = _out(out_dir, f"{title} - Satisfying ASMR #shorts")
            progress((k + 0.3) / count, f"Rendering {title}")
            core.run(C, p, on_frame=lambda f, k=k: progress((k + 0.3 + 0.7 * f) / count))
            return p
        p = _item(progress, f"video {k + 1}/{count} ({title})", make)
        if p:
            history.add("battle", history.sig(title), f"{kind}:{C.SEED}")
            used.add(history.sig(title))
            out.append(p)
        progress((k + 1) / count, f"Finished {k + 1}/{count}")
    return out


# ------------------------------------------------------------------ piano balls (every note is a ball that lands on its key)
def piano(params, out_dir, progress):
    import audit2, core, songs as lib, stage
    count = int(params.get("count", 1))
    songs = [x for x in (params.get("songs") or []) if x in lib.LIBRARY] or lib.NAMES
    rng = random.Random(params.get("seed") or time.time())
    used, ideas = _used(params), _ideas(params.get("idea"), count, True)
    _leftover(progress, ideas, count)
    out = []
    for k in range(count):
        idea = ideas[k % len(ideas)] if ideas else ""
        named = _named(idea, songs)
        name = named or history.rotate("piano_song", _unused(songs, used, "song"), rng)
        used.add(("song", name))
        if idea:
            _note(progress, f"'{idea[:60]}': " + (name if named else f"no song of that name, made {name} instead"))
        design = history.rotate("piano_design", stage.PIANOS, rng)
        def make(k=k, name=name, design=design):
            C = stage.piano(name, design, rng)
            progress((k + 0.1) / count, f"Checking timing ({name})")
            issues = audit2.audit(C)[2]
            if issues:
                raise RuntimeError(f"{name}: " + ", ".join(issues))
            p = _out(out_dir, f"Guess The Song - {name} Played By Falling Balls #shorts")
            progress((k + 0.3) / count, f"Rendering {name}")
            core.run(C, p, on_frame=lambda f, k=k: progress((k + 0.3 + 0.7 * f) / count))
            return p
        p = _item(progress, f"video {k + 1}/{count} ({name})", make)
        if p:
            out.append(p)
        progress((k + 1) / count, f"Finished {k + 1}/{count}")
    return out


# ------------------------------------------------------------------ interview questions (300 hand-checked problems with animated working-out)
def _iq_problems():
    import importlib, sys
    d = str(Path(__file__).resolve().parent / "iq")
    if d not in sys.path:
        sys.path.insert(0, d)
    import iq_engine
    iq_engine.register()
    probs = []
    for f in sorted(Path(d).glob("iq_problems_*.py")):
        probs += importlib.import_module(f.stem).PROBLEMS
    return iq_engine, [x for x in probs if "qparts" in x and "steps" in x]


def _iq_spec(E, pr):
    beats, parts = [], []
    hook = [{"k": "big", "text": pr["hook_text"], "col": "y", "size": 104, "y": 650, "dur": 0.2}]
    if pr.get("hook_sub"):
        hook[0]["sub"] = pr["hook_sub"]
    beats.append(dict(say=pr["hook_say"], nocards=True)); parts.append(hook)
    beats.append(dict(say=pr["q"], nocards=True, steps=[E.clean(x) for x in pr.get("qsteps", [])])); parts.append(pr["qparts"])
    for st in pr["steps"]:
        b = dict(say=st["say"], nocards=True)
        if st.get("steps"):
            b["steps"] = [E.clean(x) for x in st["steps"]]
        if st.get("stamp"):
            b["stamp"] = ("WRONG", "#ff5c8a") if st["stamp"] == "WRONG" else (st["stamp"], "#ffd24d")
        beats.append(b); parts.append(st["parts"])
    beats.append(dict(say=pr["ans_say"], answer=pr["ans"], nocards=True)); parts.append(pr.get("aparts", []))
    beats.append(dict(say="Follow for more interview questions.", nocards=True)); parts.append([])
    return dict(title=f"{pr['org']} Interview Question", subtitle=pr["sub"], tags=(pr["tag"], "INTERVIEW QUESTION"), headline=pr["title"],
                scene="dsl", params={"beats": parts}, cta_tag="INTERVIEW QUESTION", hook_tag="CAN YOU SOLVE IT?", beats=beats)


def interview(params, out_dir, progress):
    E, probs = _iq_problems()
    count = int(params.get("count", 1))
    rng = random.Random(params.get("seed") or time.time())
    done = history.seen("interview")
    if params.get("idea"):
        _note(progress, "Interview Questions come from a fixed set of 300; your idea text was not used")
    fresh = [x for x in probs if history.sig(x["title"]) not in done]
    rng.shuffle(fresh)
    out = []
    for k, pr in enumerate(fresh[:count]):
        p = _out(out_dir, f"{pr['title']} - Interview Question")
        renderer.render(_iq_spec(E, pr), p, theme=renderer.THEMES["midnight"], voice="am_adam",
                        progress=lambda f, m, k=k: progress((k + f) / count, m))
        history.add("interview", history.sig(pr["title"]))
        out.append(p)
        progress((k + 1) / count, f"Finished {k + 1}/{count}")
    if not fresh:
        raise RuntimeError("All 300 interview questions have been made already.")
    return out


GENERATORS = {"balls": balls, "music": music, "math": math, "story": story, "rays": rays, "battle": battle, "piano": piano, "interview": interview}
