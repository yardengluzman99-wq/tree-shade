"""בדיקות. הרצה: python test_shade.py"""
import json
import math
from itertools import combinations

from shapely.geometry import box

from shade import (PLAZA, SEATING, SPECIES, Species, Tree, at, blocked_share, misses, shadow_length,
                   shadows, sun_position, tree_shadow, web_day, web_scene)

# צמרת גלילית: גובה 4-10 מ', רדיוס 3
CYLINDER = Species("t", "t", "", 10, 6, 4, 1.0, 1.0, ((0, 1), (1, 1)))


def noon(month, day):
    return max(sun_position(at(month, day, 10 + m / 60))[0] for m in range(0, 240, 2))


def test_sun_matches_hand_calculation():
    # גובה בצהריים = 90 - קו רוחב + נטיית השמש (23.44 ביוני, 23.44- בדצמבר)
    assert abs(noon(6, 21) - (90 - 31.778 + 23.44)) < 0.2
    assert abs(noon(12, 21) - (90 - 31.778 - 23.44)) < 0.2


def test_shadow_length():
    assert math.isclose(shadow_length(10, 45), 10)


def test_shadow_shape_by_hand():
    # שמש בדרום ב-45 מעלות: הצל צפונה, מ-(4-3) עד (10+3), פרט לגזע שמתחיל בעץ
    s = tree_shadow(Tree(0, 0, CYLINDER), 45, 180)
    west, south, east, north = s.bounds
    assert abs(north - 13) < 0.01 and abs(east - 3) < 0.02 and abs(west + 3) < 0.02
    assert south > -0.2
    # שטח = עיגול + מלבן 6x6 (ועוד קצת גזע)
    assert abs(s.area - (math.pi * 9 + 36)) < 1


def test_every_species_casts_a_different_shadow():
    for sun in ((78, 180), (58, 264), (35, 186)):
        shapes = [tree_shadow(Tree(0, 0, k), *sun) for k in SPECIES.values()]
        for a, b in combinations(shapes, 2):
            # פחות מ-75% חפיפה בין כל שני סוגים
            assert a.intersection(b).area / a.union(b).area < 0.75


def test_changing_species_changes_result():
    def seating(kind):
        return json.loads(web_scene(json.dumps([{"x": 14, "y": 8, "kind": kind}]), 6, 13))["seating"]
    values = [seating(k) for k in SPECIES]
    assert len({round(v) for v in values}) == len(values), values


def test_no_double_count():
    tree = Tree(15, 8, SPECIES["carob"])
    one = blocked_share(shadows([tree], at(6, 21, 13))[2], PLAZA)
    two = blocked_share(shadows([tree, tree], at(6, 21, 13))[2], PLAZA)
    assert one > 0 and math.isclose(one, two, rel_tol=1e-6)


def test_night_has_no_shadow():
    assert json.loads(web_scene('[{"x":15,"y":8,"kind":"pine"}]', 6, 23))["plaza"] == 0


def test_deciduous_blocks_less_in_winter():
    trees = [Tree(15, 5, SPECIES["hackberry"])]
    _, _, parts = shadows(trees, at(12, 21, 12))
    assert parts[0][0] == SPECIES["hackberry"].winter
    assert blocked_share(parts, box(-50, -50, 80, 80)) > 0


def test_day_curve():
    day = json.loads(web_day('[{"x":15,"y":8,"kind":"carob"}]', 6))
    assert len(day) == 31 and day[-1][1] is None and max(v or 0 for _, v in day) > 30


def test_quick_check_never_drops_a_real_shadow():
    trees = [Tree(x, y, k) for x in range(0, 31, 6) for y in range(0, 21, 5) for k in SPECIES.values()]
    for month, hour in ((6, 9), (6, 15), (12, 9), (12, 14)):
        el, az, parts = shadows(trees, at(month, 21, hour))
        for t, (_, shape) in zip(trees, parts):
            assert not (misses(t, az, SEATING) and shape.intersects(SEATING))


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for name, f in tests:
        f()
        print("OK  ", name)
    print(f"{len(tests)}/{len(tests)} passed")
