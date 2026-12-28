"""חישוב צל של עצים על תוכנית.

astral  - איפה השמש נמצאת בשמיים (גובה ואזימוט) בתאריך ובשעה נתונים
shapely - גאומטריה: צורת הצל, איחוד צללים חופפים, חיתוך עם גבול הכיכר
"""
import json
import math
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import azimuth, elevation
from shapely.geometry import LineString, MultiPoint, Polygon, box
from shapely.ops import unary_union

TZ = ZoneInfo("Asia/Jerusalem")
JERUSALEM = Observer(latitude=31.778, longitude=35.235, elevation=0)
MIN_SUN = 3  # מעלות. מתחת לזה הצל כמעט אינסופי ואין טעם לחשב

# צורת הצמרת מהצד: (גובה יחסי בתוך הצמרת, רוחב יחסי), מלמטה למעלה
COLUMN = ((0, .55), (.1, .9), (.3, 1), (.6, .8), (.85, .4), (1, .04))
UMBRELLA = ((0, .3), (.3, .85), (.5, 1), (.75, .85), (1, .35))
DOME = ((0, .75), (.2, 1), (.55, .92), (.8, .65), (1, .2))
OVAL = ((0, .3), (.2, .75), (.5, 1), (.75, .82), (.92, .45), (1, .15))
ROUND = ((0, .45), (.25, .9), (.5, 1), (.75, .85), (1, .3))


@dataclass(frozen=True)
class Species:
    key: str
    name: str
    note: str
    height: float          # גובה העץ, מ'
    crown: float           # קוטר הצמרת, מ'
    trunk: float           # גובה הגזע עד תחילת הצמרת, מ'
    summer: float          # כמה מהשמש הצמרת חוסמת בקיץ (0-1)
    winter: float          # כמה היא חוסמת בחורף (0-1)
    profile: tuple         # צורת הצמרת. ריק = דקל, שמחושב לפי כפות


# המידות והצפיפויות הן הנחות תכנון להמחשה, לא נתונים ממקור. אפשר לשנות כאן.
SPECIES = {s.key: s for s in (
    Species("cypress", "ברוש מצוי", "עמוד צר, ירוק-עד", 15, 2.6, 0.6, .92, .92, COLUMN),
    Species("pine", "אורן הצנובר", "מטרייה גבוהה, ירוק-עד", 14, 11, 9.0, .80, .80, UMBRELLA),
    Species("carob", "חרוב מצוי", "כיפה נמוכה ורחבה, ירוק-עד", 7, 9, 1.5, .92, .92, DOME),
    Species("palm", "תמר מצוי", "כפות, צל מפוספס", 14, 8, 11.5, .85, .85, ()),
    Species("hackberry", "מיש דרומי", "צמרת גבוהה, נשיר", 14, 9, 3.5, .78, .28, OVAL),
    Species("olive", "זית אירופי", "קטן ואוורירי, ירוק-עד", 5.5, 5.5, 1.4, .60, .60, ROUND),
)}


@dataclass(frozen=True)
class Tree:
    x: float               # מזרח, מ'
    y: float               # צפון, מ'
    kind: Species


def sun_position(when):
    """(גובה, אזימוט) של השמש במעלות. אזימוט 0 = צפון, 90 = מזרח."""
    return elevation(JERUSALEM, when), azimuth(JERUSALEM, when)


def shadow_length(height, sun_elevation):
    return height / math.tan(math.radians(sun_elevation))


def _disc(cx, cy, r, n=28):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
            for i in range(n)]


def _palm_fronds(kind, n=13):
    """כל כף היא קשת: יוצאת מראש הגזע, עולה מעט וצונחת בקצה."""
    top, reach = kind.trunk + 1.0, kind.crown / 2
    for i in range(n):
        a = 2 * math.pi * i / n
        yield [(t * reach * math.cos(a), t * reach * math.sin(a),
                top + 5.6 * t * (0.75 - t)) for t in (0, .25, .5, .75, 1)]


def tree_shadow(tree, sun_elevation, sun_azimuth):
    """הצל על קרקע מישורית: כל נקודה בגובה z זזה z/tan(גובה השמש) הרחק מהשמש."""
    if sun_elevation < MIN_SUN:
        return Polygon()
    k = tree.kind
    away = math.radians(sun_azimuth + 180)
    per_metre = shadow_length(1, sun_elevation)
    dx, dy = math.sin(away) * per_metre, math.cos(away) * per_metre

    def ground(x, y, z):
        return tree.x + x + dx * z, tree.y + y + dy * z

    if k.profile:
        size = k.height - k.trunk
        discs = [_disc(*ground(0, 0, k.trunk + f * size), w * k.crown / 2) for f, w in k.profile]
        parts = [MultiPoint(a + b).convex_hull for a, b in zip(discs, discs[1:])]
        trunk_top = k.trunk + 0.3 * size
    else:
        widths = (.1, .34, .32, .2, .04)       # הכף מתרחבת באמצע ומתחדדת בקצה
        parts = []
        for frond in _palm_fronds(k):
            discs = [_disc(*ground(*p), w, 8) for p, w in zip(frond, widths)]
            parts += [MultiPoint(a + b).convex_hull for a, b in zip(discs, discs[1:])]
        trunk_top = k.trunk + 1.0
    parts.append(LineString([ground(0, 0, 0), ground(0, 0, trunk_top)]).buffer(0.17, 3))
    return unary_union(parts)


def is_bare(kind, month):
    """עץ נשיר נחשב בשלכת מדצמבר עד מרץ (הנחה)."""
    return kind.winter < kind.summer and month in (12, 1, 2, 3)


def density(kind, month):
    return kind.winter if is_bare(kind, month) else kind.summer


def blocked_share(parts, area):
    """אחוז השמש שנחסמת. בחפיפה קובע הצל הצפוף יותר, כדי לא לספור פעמיים."""
    blocked, covered = 0.0, Polygon()
    for dens, shape in sorted(parts, key=lambda p: -p[0]):
        fresh = shape.intersection(area).difference(covered)
        blocked += dens * fresh.area
        covered = covered.union(fresh)
    return 100 * blocked / area.area


def shadows(trees, when):
    el, az = sun_position(when)
    return el, az, [(density(t.kind, when.month), tree_shadow(t, el, az)) for t in trees]


def at(month, day, hour, year=2027):
    minutes = round(hour * 60)
    return datetime(year, month, day, minutes // 60, minutes % 60, tzinfo=TZ)


# כיכר לדוגמה, 30x20 מ', עם אזור ישיבה
PLAZA = box(0, 0, 30, 20)
SEATING = box(11, 7, 19, 12)


# ---- החיבור לאתר: מקבלים ומחזירים JSON ----

def _trees(raw):
    return [Tree(t["x"], t["y"], SPECIES[t["kind"]]) for t in json.loads(raw)]


def _rings(shape):
    polygons = getattr(shape, "geoms", [shape])
    return [[[round(x, 2), round(y, 2)] for x, y in ring.coords]
            for p in polygons if not p.is_empty for ring in (p.exterior, *p.interiors)]


def web_species():
    return json.dumps([{**s.__dict__, "deciduous": s.winter < s.summer}
                       for s in SPECIES.values()], ensure_ascii=False)


def web_scene(raw, month, hour):
    trees = _trees(raw)
    el, az, parts = shadows(trees, at(month, 21, hour))
    return json.dumps({
        "elevation": el, "azimuth": az,
        "plaza": blocked_share(parts, PLAZA), "seating": blocked_share(parts, SEATING),
        "perMetre": shadow_length(1, el) if el >= MIN_SUN else None,
        "shadows": [{"rings": _rings(s), "area": s.area, "bare": is_bare(t.kind, month)}
                    for t, (_, s) in zip(trees, parts)],
    })


def misses(tree, sun_azimuth, area):
    """בדיקה מהירה: הצל הוא רצועה ישרה, ואם היא עוברת רחוק מהשטח אין מה לחשב."""
    x0, y0, x1, y1 = area.bounds
    a = math.radians(sun_azimuth)
    across = ((x0 + x1) / 2 - tree.x) * math.cos(a) - ((y0 + y1) / 2 - tree.y) * math.sin(a)
    return abs(across) > tree.kind.crown / 2 + math.hypot(x1 - x0, y1 - y0) / 2 + 0.5


def web_day(raw, month):
    """הצל באזור הישיבה לאורך היום. None = השמש נמוכה מדי."""
    trees, day = _trees(raw), []
    for i in range(10, 41):
        when = at(month, 21, i / 2)
        el, az = sun_position(when)
        near = [t for t in trees if not misses(t, az, SEATING)]
        day.append([i / 2, blocked_share(shadows(near, when)[2], SEATING) if el >= MIN_SUN else None])
    return json.dumps(day)
