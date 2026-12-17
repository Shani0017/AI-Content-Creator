"""idea -> simulation resolution and AI timeout tests. Run: .venv\\Scripts\\python.exe tests_ideas.py"""
import sys, tempfile, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "forge" / "engine"))
from forge import gens, llm
import audit2, core
audit2.audit = lambda C: (C.__name__, 60, [], 0)
core.run = lambda C, p, on_frame=None: Path(p).write_bytes(b"x")
seen = []
orig = core.run
core.run = lambda C, p, on_frame=None: (seen.append(C.TITLE), orig(C, p, on_frame))[1]

class P:
    def __init__(s): s.notes, s.fails = [], []; s.note = s.notes.append
    def __call__(s, f, m=""): pass
    def fail(s, l, e): s.fails.append(str(l))

def run(text, count):
    seen.clear(); pr = P()
    gens.balls({"count": count, "hint": text, "batch": uuid.uuid4().hex}, Path(tempfile.mkdtemp()), pr)
    return list(seen), pr

N = ["Honeycomb Rain", "Wave Bricks", "Piano Smash", "Spiral Galaxy", "Target Rings"]
V = {"plain": "\n".join(N), "crlf": "\r\n".join(N), "bullets": "\n".join("\u2022 " + n for n in N), "dash": "\n".join("- " + n for n in N),
     "num": "\n".join(f"{i+1}. {n}" for i, n in enumerate(N)), "num2": "\n".join(f"{i+1}) {n}" for i, n in enumerate(N)),
     "lower": "\n".join(n.lower() for n in N), "upper": "\n".join(n.upper() for n in N), "commas": ", ".join(N), "trail": "\n".join(n + ("," if i % 2 else ".") for i, n in enumerate(N)),
     "spaces": "\n".join("   " + n.replace(" ", "    ") + "  " for n in N), "smart": "\n".join("\u201c" + n + "\u201d" for n in N),
     "nbsp": "\n".join(n.replace(" ", "\u00a0") for n in N), "zw": "\n".join(n.replace(" ", "\u200b ") for n in N),
     "plural": "\n".join(n + "s" for n in N), "joined": "\n".join(n.replace(" ", "") for n in N), "hyphen": "\n".join(n.replace(" ", "-") for n in N),
     "semicolon": "; ".join(N), "blank": "\n\n".join(N)}
for k, v in V.items():
    got, pr = run(v, 5)
    assert got == [n.upper() for n in N], (k, got, pr.notes)
    assert all("no simulation has this name" not in x for x in pr.notes), (k, pr.notes)
print("typed variants OK:", len(V))

# unknown idea: clear message, others still made
got, pr = run("Honeycomb Rain\nBanana Cannon Disco\nPiano Smash", 3)
assert got[0] == "HONEYCOMB RAIN" and got[2] == "PIANO SMASH" and len(got) == 3 and not pr.fails, (got, pr.fails)
assert any("Banana Cannon Disco" in x and ("no simulation" in x) for x in pr.notes), pr.notes
print("unknown idea OK:", [x for x in pr.notes if "Banana" in x][0])

# AI: every call bounded, failure remembered
import requests
llm.reset()
requests.get = lambda *a, **k: type("R", (), {"json": lambda s: {"models": [{"name": "m"}]}})()
t = []
def post(*a, **k): t.append(k["timeout"]); raise requests.ReadTimeout("Read timed out")
requests.post = post
for to in (300, 90, 60):
    llm.reset()
    try: llm.chat("x", timeout=to)
    except requests.ReadTimeout: pass
assert all(x[0] == 3 and x[1] <= 120 for x in t), t
print("AI timeouts bounded OK", t)
