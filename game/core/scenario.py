"""Timeline for external stimuli. Only Core acknowledgements count as events."""

import random

from game.adapter.hospital import Rejected, config, waiting

S = config("scenarios")
STORY = config("story")
WATCH = {"aging", "resume", "preempt", "congestion", "care", "ambulance"}
LEVELS = ("GREEN", "YELLOW", "RED")


class Director:
    def __init__(self, hospital, seed, chapter=0):
        self.h = hospital
        r = random.Random(seed)
        self.chapter = chapter
        self.version = self.cursor = self.tick = 0
        self.bells = set()
        self.stats = {
            "ambulance": 0,
            "bell": 0,
            "ward": 0,
            "aging": 0,
            "preempt": 0,
            "resume": 0,
            "peak": 0,
            "light": "GREEN",
            "arrivals": 0,
            "visits": 0,
        }
        self.plan = []
        self.phase = ""
        if chapter:
            hospital.present("prepare", chapter, "confirm")
            hospital.present("arrivals", 0)
            hospital.present("speed", S["storySpeed"])
            hospital.present("run")
            events = STORY[chapter - 1][4] if len(STORY[chapter - 1]) > 4 else []
            self.plan = [(t, event, None) for t, event in events]
            self.phase = STORY[chapter - 1][0]
        else:
            hospital.call(
                "RESOURCES", *(S[k] for k in ["nurses", "doctors", "er", "stations", "beds", "carts"])
            )
            hospital.call("SIM", "start", seed, S["initial"], 8, 1)
            hospital.refresh()
            phases = S["phases"]
            for i, (start, label, interval) in enumerate(phases):
                if start:
                    self.plan.append((start, "phase", label))
                else:
                    self.phase = label
                end = phases[i + 1][0] if i + 1 < len(phases) else config("balance")["round"]
                for t in range(start or interval, end, interval):
                    self.plan.append(
                        (
                            t,
                            "arrival",
                            (
                                r.choice(S["levels"]),
                                0,
                                int(r.random() < S["bedProbability"]),
                                r.randint(0, S["arrivalDelayMs"]),
                            ),
                        )
                    )
            self.plan += [(t, "ambulance", None) for t in S["ambulances"]]
            for kind, key in [("bell", "bells"), ("ward", "ward"), ("king", "king")]:
                n = r.randint(*S[key])
                a, b = S[kind + "Window"]
                span = (b - a) / n
                for i in range(n):
                    t = round(a + (i + r.uniform(0.15, 0.85)) * span)
                    self.plan.append(
                        (t, kind, r.randrange(4) if kind == "king" else t + S["retryWindow"])
                    )
            self.plan.sort(key=lambda item: item[0])
        self.cursor = max((e["id"] for e in hospital.state["events"]), default=0)

    def event(self, kind, value, game):
        h = self.h
        if kind == "phase":
            self.phase = value
            game.note(kind, value)
        elif kind == "king":
            game.gift(value)
        elif self.chapter:
            h.present("incident", event=kind)
            game.note(
                kind,
                {
                    "bell": "現場按鈴",
                    "ambulance": "救護車抵達",
                    "crisis": "留觀異常通報",
                    "batch": "新增五位到院",
                    "burst": "突發到院開始",
                }[kind],
            )
        elif kind == "arrival":
            h.refresh("EXPERIMENT", "arrival", *value)
        elif kind == "ambulance":
            h.call("SIM", "event", "ambulance")
            self.stats[kind] += 1
            game.note(kind, "救護車抵達")
        elif kind == "ward":
            p = next(
                (
                    p
                    for p in h.state["patients"]
                    if p["observation"]["active"] and not p["emergency_state"]
                ),
                None,
            )
            if not p:
                return False
            h.call("CARE_DEMO", "round", p["id"])
            self.stats[kind] += 1
            game.note(kind, p["code"] + " 留觀巡房")
        elif kind == "bell":
            if not next(waiting(h.state), None):
                return False
            task = h.call("BELL")
            if task["id"] in self.bells:
                return False
            self.bells.add(task["id"])
            self.stats[kind] += 1
            game.note(kind, f"候診區按鈴 #{task['id']}")
        return True

    def step(self, game):
        self.tick += 1
        t = self.tick / 4
        h = self.h
        for task_id in self.bells:
            h.service_bell(task_id)
        h.refresh("EXPERIMENT", "step", 1)
        changed = False
        while self.plan and self.plan[0][0] <= t:
            _, kind, value = self.plan.pop(0)
            try:
                ok = self.event(kind, value, game)
                changed |= ok
            except Rejected as exc:
                ok = False
                game.note("error", f"{kind} 未觸發 · {exc}")
            if not ok and not self.chapter and kind in ("bell", "ward") and t + S["retry"] <= value:
                self.plan.append((t + S["retry"], kind, value))
                self.plan.sort(key=lambda item: item[0])
        if changed:
            h.refresh()
        self.version += 1
        s, stats = h.state, self.stats
        for e in reversed(s["events"]):
            if e["id"] <= self.cursor:
                continue
            self.cursor = e["id"]
            kind = e["kind"]
            if kind == "aging":
                stats["aging"] += 1
            if kind in WATCH and not (kind == "ambulance" and "救護車抵達" in e["message"]):
                game.note(kind, e["message"])
        load = s["resource_load"]
        stats.update(
            peak=max(stats["peak"], load["score"]),
            light=max(stats["light"], load["state"], key=LEVELS.index),
            preempt=s["statistics"]["preempted"],
            resume=s["performance"]["resumed"],
            arrivals=s["simulation"]["spawned"],
            visits=s["performance"]["visits_done"],
        )
        return s
