"""Song library for Music Balls and Piano Balls - public-domain / traditional melodies only (our own note data).

Every entry: name -> (bpm, notes, source). Notes are "C4 D4:2 F#4:.5 R:1": pitch (C4 = middle C), ':beats' (default 1), R = rest.
Status rule: traditional, or the composer died more than 70 years ago (year given).
"""
import re

import sims_i  # the first 23 melodies live in sims_h / sims_i

_STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def parse(text):
    out = []
    for tok in text.split():
        p, _, ln = tok.partition(":")
        beats = float(ln) if ln else 1.0
        if p == "R":
            out.append((None, beats))
            continue
        m = re.fullmatch(r"([A-G])([#b]?)(\d)", p)
        if not m:
            raise ValueError("bad note " + tok)
        out.append((12 * (int(m[3]) + 1) + _STEP[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]], beats))
    return out


# (bpm, source) for the original 23
_OLD = {
    "Fur Elise": (68, "Beethoven (d.1827)"), "Ode To Joy": (116, "Beethoven (d.1827)"), "Twinkle Twinkle": (112, "traditional French, 18th c."),
    "Jingle Bells": (132, "J. L. Pierpont (d.1893)"), "Happy Birthday": (100, "M. J. Hill (d.1916); ruled public domain 2016"),
    "Frere Jacques": (116, "traditional French"), "Amazing Grace": (90, "traditional, 'New Britain' 1835"),
    "Mary Had A Little Lamb": (120, "traditional American, 19th c."), "When The Saints": (140, "traditional spiritual"),
    "Row Row Row Your Boat": (96, "traditional, 1852"), "London Bridge": (112, "traditional English"), "Old MacDonald": (120, "traditional"),
    "Hot Cross Buns": (108, "traditional English"), "Yankee Doodle": (120, "traditional, 18th c."), "Oh Susanna": (118, "S. Foster (d.1864)"),
    "Silent Night": (92, "F. Gruber (d.1863)"), "Joy To The World": (110, "L. Mason (d.1872) / traditional"), "Auld Lang Syne": (100, "traditional Scottish"),
    "Greensleeves": (96, "traditional English, 16th c."), "Brahms Lullaby": (84, "Brahms (d.1897)"), "Eine Kleine Nachtmusik": (128, "Mozart (d.1791)"),
    "Canon In D": (76, "Pachelbel (d.1706)"), "Deck The Halls": (120, "traditional Welsh"),
}

LIBRARY = {}
for _n, (_bpm, _src) in _OLD.items():
    _div = 4.0 if _n == "Fur Elise" else 2.0
    LIBRARY[_n] = (_bpm, [(m, ln / _div) for m, ln in sims_i.SONGS[_n]], _src)


def _add(name, bpm, source, notes):
    LIBRARY[name] = (bpm, parse(notes), source)


_add("Minuet In G", 116, "C. Petzold (d.1733)",
     "D5 G4:.5 A4:.5 B4:.5 C5:.5 D5 G4 G4 E5 C5:.5 D5:.5 E5:.5 F#5:.5 G5 G4 G4 C5 D5:.5 C5:.5 B4:.5 A4:.5 B4 C5:.5 B4:.5 A4:.5 G4:.5 F#4 G4:.5 A4:.5 B4:.5 G4:.5 A4:3")
_add("Hall Of The Mountain King", 120, "Grieg (d.1907)",
     "B3:.5 C#4:.5 D4:.5 E4:.5 F#4:.5 D4:.5 F#4 F4:.5 C#4:.5 F4 E4:.5 C4:.5 E4 B3:.5 C#4:.5 D4:.5 E4:.5 F#4:.5 D4:.5 F#4:.5 B4:.5 A4:.5 F#4:.5 D4:.5 F#4:.5 A4:2")
_add("Can Can", 144, "Offenbach (d.1880)",
     "C5:2 D5:.5 F5:.5 E5:.5 D5:.5 G5 G5 G5:.5 A5:.5 E5:.5 F5:.5 D5 D5 D5:.5 F5:.5 E5:.5 D5:.5 C5:.5 C6:.5 B5:.5 A5:.5 G5:.5 F5:.5 E5:.5 D5:.5")
_add("William Tell", 144, "Rossini (d.1868)",
     "G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 C5:.5 D5:.5 E5:.5 G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 C5:.5 E5:.25 E5:.25 D5:.5 B4:.5 G4:.5 G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 C5:.5 D5:.5 E5:.5 C5:.25 E5:.25 G5:1.5 F5:.25 E5:.25 D5:.25 C5:.5 E5:.5 C5:1")
_add("Mozart Symphony 40", 112, "Mozart (d.1791)",
     "Eb5:.5 D5:.5 D5 Eb5:.5 D5:.5 D5 Eb5:.5 D5:.5 D5 Bb5 R Bb5:.5 A5:.5 G5 G5:.5 F5:.5 Eb5 Eb5:.5 D5:.5 C5 C5 R D5:.5 C5:.5 C5 D5:.5 C5:.5 C5 D5:.5 C5:.5 C5 A5 R A5:.5 G5:.5 F#5 F#5:.5 Eb5:.5 D5 D5:.5 C5:.5 Bb4 Bb4")
_add("Rondo Alla Turca", 118, "Mozart (d.1791)",
     "B4:.25 A4:.25 G#4:.25 A4:.25 C5:.5 R:.5 D5:.25 C5:.25 B4:.25 C5:.25 E5:.5 R:.5 F5:.25 E5:.25 D#5:.25 E5:.25 B5:.25 A5:.25 G#5:.25 A5:.25 B5:.25 A5:.25 G#5:.25 A5:.25 C6:1 A5:.5 C6:.5 B5:.5 A5:.5 G5:.5 A5:.5 B5:.5 A5:.5 G5:.5 A5:.5 B5:.5 A5:.5 G5:.5 F#5:.5 E5:1")
_add("Beethoven Fifth", 100, "Beethoven (d.1827)",
     "R:.5 G4:.5 G4:.5 G4:.5 Eb4:2 R:.5 F4:.5 F4:.5 F4:.5 D4:2 R:.5 G4:.5 G4:.5 G4:.5 Eb4:.5 Ab4:.5 Ab4:.5 Ab4:.5 G4:.5 Eb5:.5 Eb5:.5 Eb5:.5 C5:2 R:.5 G4:.5 G4:.5 G4:.5 D4:.5 Ab4:.5 Ab4:.5 Ab4:.5 G4:.5 F5:.5 F5:.5 F5:.5 D5:2")
_add("Swan Lake", 100, "Tchaikovsky (d.1893)",
     "E5:2 A4:.5 B4:.5 C5:.5 D5:.5 E5:1.5 C5:.5 E5:1.5 C5:.5 E5:1.5 A4:.5 C5:.5 A4:.5 F4:.5 C5:.5 A4:2 R:.5 D5:.5 C5:.5 B4:.5 E5:2 A4:.5 B4:.5 C5:.5 D5:.5 E5:1.5 C5:.5 E5:1.5 C5:.5 E5:1.5 A4:.5 C5:.5 A4:.5 F4:.5 C5:.5 A4:2")
_add("Sugar Plum Fairy", 76, "Tchaikovsky (d.1893)",
     "G5:.25 E5:.25 G5:.5 F#5:.5 D#5:.5 E5:.5 D5:.25 D5:.25 D5:.5 C#5:.25 C#5:.25 C#5:.5 C5:.25 C5:.25 C5:.5 B4:.25 E5:.25 C5:.25 E5:.25 B4:1 R:.5 G4:.25 E4:.25 G4:.5 F#4:.5 B4:.5 G4:.5 B4:.25 B4:.25 B4:.5 A#4:.25 A#4:.25 A#4:.5 A4:.25 A4:.25 A4:.5 G4:1")
_add("Bridal Chorus", 96, "Wagner (d.1883)",
     "C4 F4:.75 F4:.25 F4:2 C4 G4:.75 E4:.25 F4:2 C4 F4:.75 Bb4:.25 Bb4 A4:.75 G4:.25 F4 E4:.75 F4:.25 G4:2 C4 F4:.75 F4:.25 F4:2 C4 G4:.75 E4:.25 F4:2 C4 F4:.75 A4:.25 C5 A4:.75 F4:.25 D4 G4 A4:.5 F4:2")
_add("Blue Danube", 168, "J. Strauss II (d.1899)",
     "C4 C4 E4 G4 G4:2 G5 G5:2 E5 E5:2 C4 C4 E4 G4 G4:2 G5 G5:2 F5 F5:2 B3 B3 D4 A4 A4:2 A5 A5:2 F5 F5:2 B3 B3 D4 A4 A4:2 A5 A5:2 E5 E5:3")
_add("Habanera", 72, "Bizet (d.1875)",
     "D5:.75 C#5:.25 C5:.5 C5:.5 C5:.333 B4:.333 A#4:.334 A4:.5 A4:.5 A4:.5 G#4:.5 G4:.75 F#4:.25 G4:.333 F#4:.333 F4:.334 E4:1 R:.5 D5:.75 C#5:.25 C5:.5 C5:.5 C5:.333 B4:.333 A#4:.334 A4:.5 A4:.5 G4:.5 F#4:.5 F4:.75 E4:.25 F4:.333 E4:.333 D#4:.334 D4:1")
_add("Toreador Song", 110, "Bizet (d.1875)",
     "C5 D5:.75 C5:.25 A4 A4 A4:.75 G4:.25 A4:.75 Bb4:.25 A4:2 Bb4 G4:.75 C5:.25 A4:2 F4 D4:.75 G4:.25 C4:2 R G4:.5 G4:.5 D5 C5:.5 Bb4:.5 A4:.5 G4:.5 A4:.5 Bb4:.5 A4 E4 A4 A4:.5 G#4:.5 B4 E5:2")
_add("Spring", 100, "Vivaldi (d.1741)",
     "E4:.5 G#4:.5 G#4:.5 G#4:.5 F#4:.25 E4:.25 B4:1.5 B4:.25 A4:.25 G#4:.5 G#4:.5 G#4:.5 F#4:.25 E4:.25 B4:1.5 B4:.25 A4:.25 G#4:.5 A4:.25 B4:.25 A4:.5 G#4:.5 F#4:.5 D#4:.5 B3:1.5")
_add("Morning Mood", 100, "Grieg (d.1907)",
     "G5:.5 E5:.5 D5:.5 C5:.5 D5:.5 E5:.5 G5:.5 E5:.5 D5:.5 C5:.5 D5:.25 E5:.25 D5:.25 E5:.25 G5:.5 E5:.5 G5:.5 A5:.5 E5:.5 A5:.5 G5:.5 E5:.5 D5:.5 C5:1.5")
_add("Pop Goes The Weasel", 168, "traditional English",
     "C4:2 C4 D4:2 D4 E4 G4 E4 C4:2 G3 C4:2 C4 D4:2 D4 E4:3 C4:2 G3 C4:2 C4 D4:2 D4 E4 G4 E4 C4:3 A4:3 D4:2 F4 E4:3 C4:3")
_add("Skip To My Lou", 126, "traditional American",
     "E4 E4 C4 C4 E4:.5 E4:.5 E4 G4:2 D4 D4 B3 B3 D4:.5 D4:.5 D4 F4:2 E4 E4 C4 C4 E4:.5 E4:.5 E4 G4:2 D4 E4:.5 F4:.5 E4 D4 C4:2 C4:2")
_add("This Old Man", 120, "traditional English",
     "G4 E4 G4:2 G4 E4 G4:2 A4 G4 F4 E4 D4 E4 F4 E4:.5 F4:.5 G4 C4 C4 C4 C4:.5 D4:.5 E4:.5 F4:.5 G4:2 D4 D4 F4 E4 D4 C4:2")
_add("Itsy Bitsy Spider", 144, "traditional American",
     "G3 C4:2 C4 C4:2 D4 E4:3 E4:2 E4 D4:2 C4 D4:2 E4 C4:3 R:2 E4:3 E4:2 F4 G4:3 G4:3 F4:2 E4 F4:2 G4 E4:3")
_add("We Wish You A Merry Christmas", 138, "traditional English",
     "G4 C5 C5:.5 D5:.5 C5:.5 B4:.5 A4 A4 A4 D5 D5:.5 E5:.5 D5:.5 C5:.5 B4 G4 G4 E5 E5:.5 F5:.5 E5:.5 D5:.5 C5 A4 G4:.5 G4:.5 A4 D5 B4 C5:2")
_add("O Christmas Tree", 104, "traditional German",
     "G4:.5 C5:.75 C5:.25 C5 D5:.5 E5:.75 E5:.25 E5 R:.5 E5:.5 D5:.5 E5:.5 F5 B4 D5 C5 R:.5 G5:.5 G5:.5 E5:.5 A5:1.5 G5:.5 G5:.5 F5:.5 F5 R:.5 F5:.5 F5:.5 D5:.5 G5:1.5 F5:.5 F5:.5 E5:.5 E5 R:.5")
_add("Hark The Herald Angels", 112, "Mendelssohn (d.1847)",
     "D4 G4 G4:1.5 F#4:.5 G4 B4 B4 A4 D5 D5 D5:1.5 C5:.5 B4 A4 B4:2 D4 G4 G4:1.5 F#4:.5 G4 B4 B4 A4 D5 A4 A4:1.5 F#4:.5 F#4:.5 E4:.5 D4:2")
_add("My Bonnie", 132, "traditional Scottish",
     "G3 E4:1.5 D4:.5 C4 D4 C4 A3 G3 E3:3 R:2 G3 E4:1.5 D4:.5 C4 C4 B3 C4 D4:5 G3 E4:1.5 D4:.5 C4 D4 C4 A3 G3 E3:3 R:2 G3 A3 D4 C4 B3 A3 B3 C4:4")
_add("Scarborough Fair", 112, "traditional English",
     "D4:2 D4 A4:2 A4 E4:1.5 F4:.5 E4 D4:3 R A4 C5 D5:2 C5 A4 B4 G4 A4:4 D5:2 D5 D5:2 C5 A4:2 A4 G4 F4 E4 C4:4 D4 A4:2 G4 F4 E4 D4 C4 D4:4")
_add("Korobeiniki", 140, "traditional Russian, 1861 poem set to folk tune",
     "E5 B4:.5 C5:.5 D5 C5:.5 B4:.5 A4 A4:.5 C5:.5 E5 D5:.5 C5:.5 B4:1.5 C5:.5 D5 E5 C5 A4 A4:2 R:.5 D5 F5:.5 A5 G5:.5 F5:.5 E5:1.5 C5:.5 E5 D5:.5 C5:.5 B4 B4:.5 C5:.5 D5 E5 C5 A4 A4 R")
_add("Sakura", 76, "traditional Japanese",
     "A4 A4 B4:2 A4 A4 B4:2 A4 B4 C5 B4 A4 B4:.5 A4:.5 F4:2 E4 C4 E4 F4 E4 E4:.5 C4:.5 B3:2 A4 B4 C5 B4 A4 B4:.5 A4:.5 F4:2 E4 C4 E4 F4 E4 E4:.5 C4:.5 B3:2")
_add("La Cucaracha", 150, "traditional Mexican",
     "C4:.5 C4:.5 C4:.5 F4:1.5 A4 R:.5 C4:.5 C4:.5 C4:.5 F4:1.5 A4 R:1.5 F4 F4:.5 E4:.5 E4:.5 D4:.5 D4:.5 C4:2 R C4:.5 C4:.5 C4:.5 E4:1.5 G4 R:.5 C4:.5 C4:.5 C4:.5 E4:1.5 G4 R:.5 C5 D5:.5 C5:.5 Bb4:.5 A4:.5 G4:.5 F4:2")
_add("The Entertainer", 80, "S. Joplin (d.1917)",
     "D4:.25 D#4:.25 E4:.25 C5:.5 E4:.25 C5:.5 E4:.25 C5:1.25 C5:.25 D5:.25 D#5:.25 E5:.25 C5:.25 D5:.25 E5:.5 B4:.25 D5:.5 C5:1.5 D4:.25 D#4:.25 E4:.25 C5:.5 E4:.25 C5:.5 E4:.25 C5:1.25 A4:.25 G4:.25 F#4:.25 A4:.25 C5:.25 E5:.5 D5:.25 C5:.25 A4:.25 D5:1.5")
_add("Prelude In C", 72, "J. S. Bach (d.1750)",
     " ".join(f"{a}:.25 {b}:.25 {c}:.25 {d}:.25 {e}:.25 {c}:.25 {d}:.25 {e}:.25 " * 2 for a, b, c, d, e in
              (("C4", "E4", "G4", "C5", "E5"), ("C4", "D4", "A4", "D5", "F5"), ("B3", "D4", "G4", "D5", "F5"), ("C4", "E4", "G4", "C5", "E5"),
               ("C4", "E4", "A4", "E5", "A5"), ("C4", "D4", "F#4", "A4", "D5"), ("B3", "D4", "G4", "D5", "G5"))))
_add("Gymnopedie No 1", 84, "E. Satie (d.1925)",
     "R F#5 A5 G5 F#5 C#5 B4 C#5 D5 A4:3 F#4:4 R F#5 A5 G5 F#5 C#5 B4 C#5 D5 A4:3 C#5:3 F#5:3 E4:3")
_add("Three Blind Mice", 120, "traditional English",
     "E4:1.5 D4:1.5 C4:3 E4:1.5 D4:1.5 C4:3 G4:1.5 F4 F4:.5 E4:3 G4:1.5 F4 F4:.5 E4:2 G4:.5 C5 C5:.5 B4:.5 A4:.5 B4:.5 C5 G4:.5 G4 G4:.5 C5 C5:.5 B4:.5 A4:.5 B4:.5 C5 G4:.5 G4:1.5 F4:1.5 E4:1.5 D4:1.5 C4:3")
_add("Au Clair De La Lune", 112, "traditional French",
     "C4 C4 C4 D4 E4:2 D4:2 C4 E4 D4 D4 C4:4 C4 C4 C4 D4 E4:2 D4:2 C4 E4 D4 D4 C4:4 D4 D4 D4 D4 A3:2 A3:2 D4 C4 B3 A3 G3:4")
_add("New World Largo", 66, "Dvorak (d.1904)",
     "E4:.75 G4:.25 G4 E4:.75 D4:.25 C4 D4:.5 E4:.5 G4:.5 E4:.5 D4:2 E4:.75 G4:.25 G4 E4:.75 D4:.25 C4 D4:.5 E4:.5 D4:.75 C4:.25 C4:2")
_add("La Donna E Mobile", 130, "Verdi (d.1901)",
     "F4 F4 F4 A4:.75 G4:.25 E4 E4 E4 E4 G4:.75 F4:.25 D4 F4 E4 D4 C#4:1.5 D4:.25 E4:.25 D4 C4:2 R C5 C5 C5 E5:.75 D5:.25 B4 B4 B4 B4 D5:.75 C5:.25 A4:2")
_add("Surprise Symphony", 108, "Haydn (d.1809)",
     "C4:.5 C4:.5 E4:.5 E4:.5 G4:.5 G4:.5 E4 F4:.5 F4:.5 D4:.5 D4:.5 B3:.5 B3:.5 G3 C4:.5 C4:.5 E4:.5 E4:.5 G4:.5 G4:.5 E4 C5:.5 C5:.5 F#4:.5 F#4:.5 G4:1.5 R:.5")
_add("Pomp And Circumstance", 88, "Elgar (d.1934)",
     "C5:1.5 B4:.25 C5:.25 D5 A4:2 G4:2 F4:1.5 E4:.5 F4 G4 D4:4 E4:1.5 F#4:.5 G4 A4 D4 G4:2 B4 E5 D5:4")
_add("Jupiter Hymn", 80, "G. Holst (d.1934)",
     "E4:.5 G4:.5 A4 C5:.75 B4:.25 B4:.5 G4:.5 C5:.5 D5:.25 C5:.25 B4 A4 B4:.5 A4:.5 G4 E4:2 E4:.5 G4:.5 A4 C5:.75 B4:.25 B4:.5 G4:.5 C5:.5 D5:.5 E5 E5 E5:.5 D5:.5 C5 D5:.5 C5:.5 B4 C5:2")

NAMES = list(LIBRARY)
