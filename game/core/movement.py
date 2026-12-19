"""Normalized EOS floor geometry, in the 1.6:1 metric used by patient_point."""

from itertools import pairwise
from math import hypot, isfinite

# Interior rectangles, then portals from the main corridor to that interior.
ROOMS = [
    ((3, 22, 8, 42), [(12, 42)]),
    *(((x - 7, x + 8, 8, 42), [(x, 42)]) for x in (32, 50, 68)),
    ((79, 97, 8, 42), [(88, 42)]),
    ((3, 21, 56, 73), [(13, 56)]),
    ((3, 21, 74, 96), [(13, 56), (13, 72), (13, 74)]),
    ((24, 36, 56, 82), [(30, 56)]),
    ((24, 36, 83, 96), [(30, 56), (30, 83)]),
    ((39, 53, 56, 83), [(46, 56)]),
    ((39, 53, 84, 96), [(46, 56), (46, 84)]),
    ((56, 77, 56, 96), [(66, 56)]),
    ((80, 97, 56, 82), [(88, 56)]),
    ((79, 97, 83, 96), [(78.5, 56), (78.5, 89), (79, 89)]),
]
HALL = (3, 97, 42, 56)
BOUNDS = (3, 97, 6, 96)


def valid(p):
    return (
        isinstance(p, (list, tuple))
        and len(p) == 2
        and all(type(n) in (float, int) and abs(n) < 1e6 and isfinite(n) for n in p)
    )


def clamp(p, rect=BOUNDS):
    x, y = p
    a, b, c, d = rect
    return (max(a, min(x, b)), max(c, min(y, d)))


def distance(a, b):
    return hypot(1.6 * (a[0] - b[0]), a[1] - b[1])


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def legal(p):
    # The side passage to surgery and the thresholds between linked rooms
    # are also legal positions when redirecting an in-progress trip.
    x, y = p
    if 56 < y <= 89 and x == 78.5:
        return (x, y), [(x, 56)]
    if 78.5 < x < 79 and y == 89:
        return (x, y), [(78.5, 56), (78.5, 89)]
    for door, low in [(13, 73), (30, 82), (46, 83)]:
        if x == door and low < y < low + 1:
            return (x, y), [(x, 56)]
    return min(
        ((clamp(p, rect), gates) for rect, gates in [(HALL, [])] + ROOMS),
        key=lambda pair: distance(pair[0], p),
    )


def route(start, target, phantom=False):
    if phantom:
        return [clamp(target)]
    _, src = legal(start)
    end, dst = legal(target)
    if src == dst:
        return [end]
    # Shared portals allow direct travel to the inner room through its door.
    common = 0
    while common < min(len(src), len(dst)) and src[common] == dst[common]:
        common += 1
    middle = [] if common else [((src or [start])[0][0], 49), ((dst or [end])[0][0], 49)]
    return list(reversed(src[common:])) + middle + dst[common:] + [end]


def steer(start, axis, amount, phantom):
    """Slide along walls and enter rooms only through their existing portals."""
    dx, dy = axis
    norm = max(1, hypot(dx, dy))
    dx, dy = dx / (1.6 * norm), dy / norm
    x, y = start
    if phantom:
        return clamp((x + dx * amount, y + dy * amount))
    # A tick may span an input lease. Never jump over a door or narrow passage.
    while amount > 1e-8:
        step = min(amount, .4)
        amount -= step
        next_point = (x + dx * step, y + dy * step)
        if x == 78.5 and y >= 56 and (y > 56 or dy > 0):
            if y == 89 and dx > 0:
                x = next_point[0]
            else:
                y = clamp(next_point, (x, x, 56, 89))[1]
            continue
        if 78.5 < x <= 79 and y == 89 and (x < 79 or dx < 0):
            x = max(78.5, next_point[0])
            continue
        if 42 <= y <= 56:
            rect = HALL
            if not 42 <= next_point[1] <= 56:
                edge = 42 if dy < 0 else 56
                gates = [g[0] for _, g in ROOMS if g[0][1] == edge]
                portal = min(gates, key=lambda p: abs(x - p[0]))
                if abs(x - portal[0]) <= 2:
                    # Door assistance costs movement distance, including alignment.
                    x, y = advance((x, y), [portal, (portal[0], edge + dy)], step)
                    continue
        else:
            rect = next((r for r, _ in ROOMS if clamp((x, y), r) == (x, y)), None)
            if rect is None:  # short passage to registration, triage or nursing
                y = next_point[1]
                continue
            left, right, low, high = rect
            if x < 22 and y >= 56:
                # The two rooms share the doorway at x=13.
                gate = 13
            else:
                gate = next(g[-1][0] for r, g in ROOMS if r == rect)
            if (next_point[1] < low and low > 8 or next_point[1] > high and high < 96):
                edge = low if dy < 0 else high
                if abs(x - gate) <= 2 and (edge in (42, 56) or gate in (13, 30, 46)):
                    x, y = advance((x, y), [(gate, edge), (gate, edge + dy)], step)
                    continue
            if left == 79 and low == 83 and next_point[0] < 79 and abs(y - 89) <= 2:
                x, y = advance((x, y), [(79, 89), (78.5, 89)], step)
                continue
        x, y = clamp(next_point, rect)
    return (x, y)


def blink(start, target, reach, phantom=False):
    # Project onto the intersection of each walkable rectangle and the range disk.
    # At a wall the closest valid point is either the projection or an edge crossing.
    candidates = []
    end = mix(start, target, min(1, reach / max(distance(start, target), 1e-9)))
    sx, sy = start
    rects = (
        [BOUNDS]
        if phantom
        else [
            HALL,
            *(r for r, _ in ROOMS),
            (78.5, 78.5, 56, 89),
            (78.5, 79, 89, 89),
            (13, 13, 73, 74),
            (30, 30, 82, 83),
            (46, 46, 83, 84),
        ]
    )
    for rect in rects:
        a, b, c, d = rect
        candidates.extend([clamp(target, rect), clamp(end, rect)])
        for x in (a, b):
            dy = (max(0, reach**2 - (1.6 * (x - sx)) ** 2)) ** 0.5
            candidates.extend(clamp((x, sy + sign * dy), rect) for sign in (-1, 1))
        for y in (c, d):
            dx = max(0, reach**2 - (y - sy) ** 2) ** 0.5 / 1.6
            candidates.extend(clamp((sx + sign * dx, y), rect) for sign in (-1, 1))
    return min(
        (p for p in candidates if distance(start, p) <= reach + 1e-8),
        key=lambda p: distance(target, p),
        default=start,
    )


def advance(start, path, amount):
    while path:
        length = distance(start, path[0])
        if length > amount:
            return mix(start, path[0], amount / length)
        start = path.pop(0)
        amount -= length
    return start


def anchor(p, code):
    i = int(p["code"][1:]) - 1
    if code == "A":
        seat = p["seat"] - 1 if p["seat"] > 0 else (p["id"] - 1) % 20
        if seat >= 20:
            k = seat - 20
            return (4.5 + k % 5 * 3.9, 60.5 + k // 5 % 3 * 4.5 + k // 15 * 0.45)
        return (4.5 + seat % 5 * 3.9, 23 + seat // 5 * 5.1)
    if code.startswith(("B", "W")):
        k = int(code[1:]) - 1
        if code.startswith("B"):
            return (58 + k % 5 * 4.1, 72 if k < 5 else 89)
        return (81.2 + k % 5 * 3.6, 66.5 if k < 5 else 76.5)
    return {
        "ENTRY": (5 + i % 4 * 2, 80 + i // 4 % 2 * 7),
        "TR01": (27.8, 76),
        "TR02": (35.6, 76),
        "TRIAGE": (25 + i % 5 * 2.4, 67 + i // 5 % 3 * 5),
        "EXIT": (6, 94),
        "AMB": (96, 49),
        "R1": (33.4, 34),
        "R2": (51.4, 34),
        "R3": (69.4, 34),
        "ER01": (84.9, 30),
        "ER02": (93.9, 30),
        "OR01": (89.4, 90),
    }.get(code, (96, 49))


def patient_position(p, state):
    if p.get("stop_position"):
        return p["stop_position"]
    m = p.get("movement")
    if not m:
        x, y = anchor(p, p["location"])
        return (x - 1.4, y - 4) if p.get("trolley") and p["location"].startswith("R") else (x, y)

    def out(code, door):
        pos = anchor(p, code)
        gates = legal(pos)[1]
        if not gates:
            return [pos]
        x, y = gates[0]
        turns = []
        if code.startswith("TR0"):
            turns = [(30, 66)]
        if code.startswith(("W", "B")):
            turns = [(x, pos[1])]
        if code in ("ENTRY", "EXIT"):
            turns = [(13, 72)]
        if code == "A" and y == 56:
            turns = [(13, 60)]
        return ([] if door else [pos] + turns) + [(x, y), (x, 49)]

    path = []
    clock = state["simulation"]["clock_ms"] if m["simulated"] else state["clock_ms"]
    for step in p["previous_movements"] + [{"movement": m, "elapsed": clock - m["at"]}]:
        move = step["movement"]
        src = out(move["from"], move["from_door"])
        dst = out(move["to"], move["to_door"])
        if move["from"] == move["to"]:
            path += src[:1] if src == dst else (src[:-1] if len(src) > len(dst) else dst[-2::-1])
        else:
            path += src + dst[::-1]
        length = sum(distance(a, b) for a, b in pairwise(path))
        point = advance(path.pop(0), path, length * max(0, step["elapsed"] / state["walk_ms"]))
        path.insert(0, point)
    return path[0]
