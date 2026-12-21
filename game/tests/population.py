"""Compare complete matched no-input runs with a single local C Core at a time."""
import json
import resource
import sys
import time
from collections import Counter

from game.adapter.hospital import Hospital
from game.core.engine import B, Engine, rank
from game.core.movement import distance


def play(g, style, tick):
    """Use the ordinary input path, with no teleport or forced target overrides."""
    if tick == 0:
        g.input("touch", value=True)
    if tick % 4 == 0:
        choices = [i for i in g.targets if not g.protection(i)]
        if choices:
            def order(i):
                gap = distance(g.pos, g.targets[i]["pos"])
                avoid = style == "switch" and i == g.streak_id and g.streak >= 2
                return avoid, gap, i
            target = min(choices, key=order)
            point = g.targets[target]["pos"]
            if distance(g.pos, point) > 2:
                if style != "basic" and distance(g.pos, point) > 12:
                    g.input("blink", point)
                g.input("move", point)
    if g.candidate() is not None:
        if style != "basic":
            for action in ("zone", "sweep", "empower"):
                g.input(action)
        if g.t >= g.cd["attack"]:
            g.input("attack")
            g.input("release")


def sample(seed, power=None, style=None):
    wall = time.monotonic()
    cpu = time.process_time()
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    h = Hospital()
    try:
        g = Engine("exam", seed, h, power=power)
        opening = Counter(p["status"] for p in h.state["patients"] if p["id"] in g.targets)
        setup = round(time.monotonic() - wall, 2)
        stay, exposed, levels = Counter(), Counter(), {}
        peak = tasks = 0
        for tick in range(720):
            g.advance(tick / 4)
            if style:
                play(g, style, tick)
            peak = max(peak, len(g.targets))
            tasks = max(tasks, sum(t["status"] != "done" for t in h.state["tasks"]))
            for i, target in g.targets.items():
                levels[i] = target["level"]
                stay[i] += .25
                if not g.protection(i):
                    exposed[i] += .25
        present = len(g.targets)
        g.advance(180)
        s = g.director.stats
        by_level = {}
        for level in sorted(set(levels.values())):
            ids = [i for i in levels if levels[i] == level]
            by_level[level] = [len(ids), sum(i in exposed for i in ids),
                               round(sum(stay[i] for i in ids)/len(ids), 1),
                               round(sum(exposed[i] for i in ids)/len(ids), 1)]
        result = dict(seed=seed, power=power, opening=opening, setup=setup, total=s["arrivals"], peak=peak, end=present,
                      tasks=tasks, levels=by_level, ambulances=s["ambulance"], load=s["meanLoad"],
                      style=style, score=g.score, rank=rank(g.score)[0], targets=len(g.struck),
                      maxLoad=s["peak"], longest=s["longest"], resume=s["resume"],
                      red=s["duration"]["RED"], er=s["utilization"]["er"],
                      nurses=s["utilization"]["nurses"], wait=s["mean"],
                      discharged=s["discharged"], preempt=s["preempt"], successes=g.successes)
    finally:
        h.close()
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    result.update(seconds=round(time.monotonic()-wall, 2), cpu=round(time.process_time()-cpu, 2),
                  coreCPU=round(c.ru_utime+c.ru_stime-children.ru_utime-children.ru_stime, 2),
                  peakKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    for scenario in sys.argv[1:] or ["baseline"]:
        if scenario == "balance":
            for seed in (31, 43, 77, 103):
                sample(seed)
            for style in ("basic", "combo", "switch"):
                sample(43, style=style)
            continue
        if scenario.isnumeric():
            B["powers"]["summon"]["interval"] = int(scenario)
            scenario = "summon"
        sample(43, None if scenario == "baseline" else scenario)
