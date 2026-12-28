"""מצייר את בלוקי העצים במבט-על לתיקייה trees, בעזרת הספרייה Pillow.

הרצה: python make_trees.py          כל העצים
       python make_trees.py palm     רק סוג אחד
כל עץ בנוי מענפים ומאלפי עלים קטנים, מהשכבה הכהה התחתונה לבהירה העליונה.
האור מגיע מלמעלה משמאל.
"""
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "trees"
SIZE, SCALE = 560, 2              # מציירים בגדול ומקטינים, כדי שהקצוות יהיו חלקים
W = 1440
C, R = W / 2, W * 0.47            # מרכז ורדיוס הצמרת
LIGHT = (-0.64, -0.77)


def rgb(text):
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def tone(ramp, s, rnd, jitter=7):
    """צבע לאורך סולם מכהה לבהיר, עם סטייה אקראית קטנה."""
    s = min(0.999, max(0, s)) * (len(ramp) - 1)
    a, b, f = ramp[int(s)], ramp[int(s) + 1], s % 1
    j = rnd.uniform(-jitter, jitter)
    return tuple(int(min(255, max(0, x + (y - x) * f + j))) for x, y in zip(a, b)) + (255,)


def leaf(d, x, y, length, width, angle, color):
    ca, sa = math.cos(angle), math.sin(angle)
    shape = ((0, 0), (.3, .42), (.62, .4), (1, 0), (.62, -.4), (.3, -.42))
    d.polygon([(x + length * u * ca - width * v * sa, y + length * u * sa + width * v * ca)
               for u, v in shape], fill=color)


def branch(d, x, y, angle, length, width, rnd, ramp, depth, bend=.35):
    """ענף מתפצל. מחזיר את הקצוות."""
    steps, ends = 7, []
    for i in range(steps):
        angle += rnd.uniform(-bend, bend) * .5
        nx, ny = x + math.cos(angle) * length / steps, y + math.sin(angle) * length / steps
        w = max(1.5, width * (1 - .5 * i / steps))
        d.line([(x, y), (nx, ny)], fill=tone(ramp, .25, rnd, 3), width=int(w + 1))
        d.line([(x - w * .2, y - w * .22), (nx - w * .2, ny - w * .22)], fill=tone(ramp, .8, rnd, 4), width=max(1, int(w * .4)))
        d.ellipse([nx - w / 2, ny - w / 2, nx + w / 2, ny + w / 2], fill=tone(ramp, .4, rnd, 3))
        x, y = nx, ny
        if depth and i in (2, 4):
            ends += branch(d, x, y, angle + rnd.choice((-1, 1)) * rnd.uniform(.45, .95),
                           length * rnd.uniform(.45, .65), w * .6, rnd, ramp, depth - 1, bend)
    if depth:
        for side in (-1, 1):
            ends += branch(d, x, y, angle + side * rnd.uniform(.2, .55), length * .55, width * .45, rnd, ramp, depth - 1, bend)
    return ends + [(x, y)]


def skeleton(d, rnd, ramp, n, reach, width, depth, bend=.35):
    turn = rnd.uniform(0, 6.28)
    for i in range(n):
        branch(d, C, C, turn + (i + rnd.uniform(-.25, .25)) / n * 2 * math.pi,
               R * reach * rnd.uniform(.85, 1.1), width * SCALE, rnd, ramp, depth, bend)


def outline(rnd, rough):
    """רדיוס הצמרת בכל כיוון: מעגל לא סדיר."""
    waves = [(k, rnd.uniform(0, 6.28), rnd.uniform(.4, 1) / k ** .5) for k in (2, 3, 5, 7, 11)]
    return lambda a: 1 - rough + rough * .5 * sum(w * math.sin(k * a + p) for k, p, w in waves) / 1.2


def foliage(d, rnd, ramp, clumps, clump, leaves, size, hole=0, rough=.08, slim=.5, contrast=1.0, spread=.52):
    """גושי עלווה. כל גוש מוצל ככדור, והגושים הפנימיים גבוהים ומוארים יותר."""
    edge, spots = outline(rnd, rough), []
    tries = 0
    while len(spots) < clumps and tries < clumps * 60:
        tries += 1
        a, q = rnd.uniform(0, 6.28), math.sqrt(rnd.uniform(hole ** 2, 1))
        rc = R * clump * rnd.uniform(.7, 1.25)
        far = (R * edge(a) - rc) * q
        x, y = C + math.cos(a) * far, C + math.sin(a) * far
        if all(math.hypot(x - u, y - v) > (rc + s) * spread for _, u, v, s in spots):
            spots.append((q + rnd.uniform(-.25, .25), x, y, rc))
    for q, x, y, rc in sorted(spots, reverse=True):       # מהשוליים הנמוכים אל המרכז הגבוה
        dome = .5 + .16 * ((x - C) * LIGHT[0] + (y - C) * LIGHT[1]) / R + .1 * (1 - q)
        for layer in range(3):
            for _ in range(leaves):
                a, m = rnd.uniform(0, 6.28), math.sqrt(rnd.random()) * (1.06, .95, .72)[layer]
                shift = (.1, 0, -.13)[layer] * rc
                px = x + math.cos(a) * m * rc - LIGHT[0] * shift
                py = y + math.sin(a) * m * rc - LIGHT[1] * shift
                lit = m * (math.cos(a) * LIGHT[0] + math.sin(a) * LIGHT[1])
                s = dome + contrast * ((-.36, -.04, .17)[layer] + .27 * lit) + rnd.uniform(-.09, .09)
                size_now = size * SCALE * rnd.uniform(.65, 1.3)
                leaf(d, px, py, size_now, size_now * slim, a + rnd.uniform(-1, 1), tone(ramp, s, rnd))


def cypress(d, rnd):
    ramp = [rgb(c) for c in ("1f2b20", "33442f", "4c5f41", "6b7d57", "93a17a")]
    edge = outline(rnd, .1)
    d.polygon([(C + math.cos(a / 30) * R * .8 * edge(a / 30), C + math.sin(a / 30) * R * .8 * edge(a / 30))
               for a in range(189)], fill=ramp[0] + (255,))
    for i in range(9000):                                  # ציציות צפופות שיוצאות מהמרכז כלפי חוץ
        q = 1 - i / 9000
        a = rnd.uniform(0, 6.28)
        far = R * edge(a) * (q * .86 + rnd.uniform(-.05, .05))
        groove = .13 * math.sin(a * 9 + q * 7) + .08 * math.sin(a * 17 - q * 5)
        s = .5 - .32 * q + .24 * (math.cos(a) * LIGHT[0] + math.sin(a) * LIGHT[1]) + groove + rnd.uniform(-.13, .13)
        n = rnd.uniform(16, 34) * SCALE * (.45 + .6 * q)
        leaf(d, C + math.cos(a) * far, C + math.sin(a) * far, n, n * .3, a + rnd.uniform(-.35, .35), tone(ramp, s, rnd))


def pine(d, rnd):
    ramp = [rgb(c) for c in ("2c3a2a", "4a5b3c", "6a7b4f", "8c9a68", "b3bb8c")]
    bark = [rgb(c) for c in ("4a3226", "7a5440", "a87c60")]
    skeleton(d, rnd, bark, 8, .37, 12, 2, .3)
    edge, tufts = outline(rnd, .09), []
    for _ in range(430):
        a, q = rnd.uniform(0, 6.28), math.sqrt(rnd.uniform(.035, 1))
        if math.sin(a * 8 + 1.3) > .82 and q < .72:          # רווחים שדרכם רואים ענפים
            continue
        tufts.append((q + rnd.uniform(-.2, .2), a, R * edge(a) * q * .9))
    for q, a, far in sorted(tufts, reverse=True):
        x, y = C + math.cos(a) * far, C + math.sin(a) * far
        base = .44 + .2 * (math.cos(a) * LIGHT[0] + math.sin(a) * LIGHT[1]) * q + rnd.uniform(-.12, .12)
        for layer in range(2):
            for _ in range(44):                              # מחטים סביב כל ציצית
                t = rnd.uniform(0, 6.28)
                n = rnd.uniform(13, 27) * SCALE * (1, .72)[layer]
                s = base + (-.24, .1)[layer] + .22 * (math.cos(t) * LIGHT[0] + math.sin(t) * LIGHT[1])
                leaf(d, x, y, n, 2.6 * SCALE, t, tone(ramp, s, rnd))


def carob(d, rnd):
    ramp = [rgb(c) for c in ("26331f", "3f5130", "5d6f41", "7d8d55", "a5b077")]
    d.ellipse([C - R * .7, C - R * .7, C + R * .7, C + R * .7], fill=ramp[0] + (255,))
    foliage(d, rnd, ramp, 74, .17, 95, 15, rough=.07, slim=.78, contrast=1.1, spread=.42)


def palm(d, rnd):
    ramp = [rgb(c) for c in ("26382c", "3d5540", "5b7354", "809368", "adb88a")]
    turn = rnd.uniform(0, 6.28)
    fronds = [(ring, turn + (i + ring * .5 + rnd.uniform(-.2, .2)) / n * 2 * math.pi, reach)
              for ring, (n, reach) in enumerate(((11, .99), (8, .8), (5, .52))) for i in range(n)]
    for ring, a, reach in fronds:
        length, curl = R * reach * rnd.uniform(.92, 1), rnd.uniform(-.5, .5)
        x, y, points = C, C, []
        for i in range(60):                                  # שדרת הכף
            t = i / 59
            b = a + curl * t * t
            x, y = x + math.cos(b) * length / 60, y + math.sin(b) * length / 60
            points.append((t, x, y, b))
        for side in (-1, 1):
            for t, x, y, b in points[5:]:                    # עלעלים משני הצדדים
                n = R * .235 * math.sin(math.pi * min(1, .14 + t * .84)) ** .7 * rnd.uniform(.85, 1.1)
                out = b + side * (1.0 - .55 * t)
                s = .3 + .13 * ring + .22 * (math.cos(out) * LIGHT[0] + math.sin(out) * LIGHT[1]) + rnd.uniform(-.08, .08)
                leaf(d, x, y, n, 5.5 * SCALE, out + rnd.uniform(-.09, .09), tone(ramp, s, rnd))
        d.line([(x, y) for _, x, y, _ in points], fill=tone(ramp, .8, rnd), width=2 * SCALE)
    for i in range(70):
        a = rnd.uniform(0, 6.28)
        leaf(d, C, C, rnd.uniform(10, 34) * SCALE, 6 * SCALE, a, tone(ramp, .5 + rnd.uniform(-.2, .35), rnd))


GREY_BARK = [rgb(c) for c in ("4b4038", "75665a", "a39485")]


def hackberry(d, rnd):
    ramp = [rgb(c) for c in ("47562f", "687a45", "8a9b60", "a9b77f", "ccd3a8")]
    skeleton(d, rnd, GREY_BARK, 6, .37, 17, 2)
    foliage(d, rnd, ramp, 66, .155, 62, 13, hole=.36, rough=.1, slim=.55, contrast=.85, spread=.47)
    skeleton(d, rnd, GREY_BARK, 5, .2, 15, 1)


def hackberry_bare(d, rnd):
    skeleton(d, rnd, GREY_BARK, 8, .4, 15, 4, .4)


def olive(d, rnd):
    ramp = [rgb(c) for c in ("4a5648", "6c7966", "909c87", "b3bca8", "dadfd0")]
    bark = [rgb(c) for c in ("4d4239", "7d6e60", "ab9c8a")]
    skeleton(d, rnd, bark, 5, .34, 20, 2, .7)
    foliage(d, rnd, ramp, 50, .15, 62, 19, hole=.24, rough=.17, slim=.26, contrast=1.05, spread=.6)


TREES = {"cypress": cypress, "pine": pine, "carob": carob, "palm": palm,
         "hackberry": hackberry, "hackberry-bare": hackberry_bare, "olive": olive}


def make(job):
    name, variant = job
    image = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    TREES[name](ImageDraw.Draw(image), random.Random(f"{name}{variant}"))
    image = image.convert("RGBa").resize((SIZE, SIZE), Image.LANCZOS).convert("RGBA")
    image.save(OUT / f"{name}-{variant}.webp", quality=84, method=6)
    return image


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    jobs = [(name, v) for v in (1, 2) for name in sys.argv[1:] or TREES]
    with ProcessPoolExecutor(4) as pool:
        for (name, v), _ in zip(jobs, pool.map(make, jobs)):
            print("saved", f"{name}-{v}.webp")
