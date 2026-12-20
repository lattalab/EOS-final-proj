"""Timeline for external stimuli. Only Core acknowledgements count as events."""

import random

from game.adapter.hospital import Rejected, config, waiting
from game.core.metrics import Metrics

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
        self.assignments = set()
        self.rounds = set()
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
        self.metrics = None
        self.phase = ""
        if chapter:
            hospital.present("prepare", chapter, "confirm")
            hospital.present("arrivals", 0)
            hospital.present("speed", S["storySpeed"])
            hospital.present("run")
            self.phase = STORY[chapter - 1]["title"]
        else:
            hospital.call(
                "RESOURCES",
                *(S[k] for k in ["nurses", "doctors", "er", "stations", "beds", "carts"]),
            )
            # The built-in initial batch makes every sixth arrival an ambulance.
            # Keep the fixed ambulance schedule separate from ordinary intake.
            hospital.call("SIM", "start", seed, 5, 8, 1)
            # Seed a few earlier arrivals with observation needs. Only the Core
            # can triage, transport, admit or discharge these patients.
            for level in S["openingLevels"]:
                hospital.refresh("EXPERIMENT", "arrival", level, 0, 1, 0)
            for _ in range(S["warmup"]):
                hospital.refresh("EXPERIMENT", "step", 4)
            active = sum(p["status"] != "discharged" for p in hospital.state["patients"])
            for _ in range(S["initial"] - active):
                hospital.refresh("EXPERIMENT", "arrival", r.choice(S["levels"]), 0,
                                 int(r.random() < S["bedProbability"]), r.randint(0, S["arrivalDelayMs"]))
            self.warm_departures = hospital.state["simulation"]["spawned"] - S["initial"]
            self.stats["arrivals"] = S["initial"]
            self.metrics = Metrics(hospital.state)
            self.stats["peak"] = hospital.state["resource_load"]["score"]
            phases = S["phases"]
            for i, (start, label, interval) in enumerate(phases):
                if start:
                    self.plan.append((start, "phase", label))
                else:
                    self.phase = label
                end = phases[i + 1][0] if i + 1 < len(phases) else config("balance")["round"]
                if not interval:
                    continue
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
                        (
                            t,
                            kind,
                            r.randrange(4) if kind == "king" else t + S["retryWindow"],
                        )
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
        elif kind == "arrival":
            h.refresh("EXPERIMENT", "arrival", *value)
            return True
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

    def activate(self, game, count):
        h = self.h
        successful = 0
        if game.power == "summon":
            before = {p["id"] for p in h.state["patients"]}
            try:
                self.event("ambulance", None, game)
            except Rejected as exc:
                game.note("error", f"召喚未成立 · {exc}")
                return 0
            h.refresh()
            for p in h.state["patients"]:
                if p["id"] not in before and p["ambulance"]:
                    self.metrics.summoned[p["id"]] = p["status"]
                    game.note("summon", p["code"] + " · 命運召喚到院")
                    successful += 1
        elif game.power == "curse":
            # Ask the Core to bring forward a real observation round. Only
            # count a newly created task, never a request or a timer change.
            for p in h.state["patients"]:
                i = p["id"]
                if not p["observation"]["active"] or p["emergency_state"]:
                    continue
                if any(t["patient_id"] == i and t["status"] != "done"
                       for t in h.state["tasks"]):
                    continue
                before = {t["id"] for t in h.state["tasks"]}
                try:
                    h.call("CARE_DEMO", "round", i)
                except Rejected:
                    continue
                h.refresh()
                task = next((t for t in h.state["tasks"] if t["id"] not in before
                             and t["patient_id"] == i and t["kind"] == "round"
                             and t["auto_managed"]), None)
                if task and task["id"] not in self.rounds:
                    self.rounds.add(task["id"])
                    successful += 1
                    game.note("care", f"{p['code']} · 權能巡房 #{task['id']}")
                    if successful >= count:
                        break
        elif game.power == "disturb":
            for i, target in game.targets.items():
                if game.protection(i):
                    continue
                task = h.challenge(i)
                if task is not None and task not in self.metrics.sos:
                    self.metrics.sos.add(task)
                    game.note("bell", f"{target['code']} · 權能 SOS #{task}")
                    successful += 1
                if successful >= count:
                    break
            if successful:
                h.refresh()
        game.sync(h.state)
        self.version += 1
        return successful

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
                changed |= ok and kind in ("ambulance", "ward", "bell")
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
            if kind == "ambulance":
                # Exams announce the accepted call above, lessons use Core events.
                if "救護車抵達" not in e["message"]:
                    game.note("reception", e["message"])
                elif self.chapter:
                    game.note("ambulance", e["message"])
            elif kind in WATCH:
                game.note(kind, e["message"])
        # Link each reassignment to the exact interrupted task, once per pair.
        for task in s["tasks"]:
            previous = task.get("preempted_task")
            if not previous or (task["id"], previous) in self.assignments:
                continue
            self.assignments.add((task["id"], previous))
            original = next((x for x in s["tasks"] if x["id"] == previous), None)
            if original:
                nurse = task["nurse"] or f"N{original['suspended_nurse']:02d}"
                game.note(
                    "preempt",
                    f"{nurse} · #{previous} {original['kind']} → "
                    f"#{task['id']} {task['kind']} · {task['location']}",
                )
        load = s["resource_load"]
        if self.metrics:
            self.metrics.sample(s)
            a, b, c = self.metrics.baseline
        else:
            a = b = c = 0
        if getattr(self, "last_light", None) != load["state"]:
            self.last_light = load["state"]
            game.note(
                "load",
                "醫院燈號 · " + {"RED": "紅", "GREEN": "綠", "YELLOW": "黃"}[self.last_light],
            )
        stats.update(
            peak=max(stats["peak"], load["score"]),
            light=max(stats["light"], load["state"], key=LEVELS.index),
            preempt=s["statistics"]["preempted"] - a,
            resume=s["performance"]["resumed"] - b,
            arrivals=s["simulation"]["spawned"] - getattr(self, "warm_departures", 0),
            visits=s["performance"]["visits_done"] - c,
        )
        return s
