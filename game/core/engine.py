"""One authoritative ruleset for score attack, lessons and practice."""

import math

from game.adapter.hospital import config
from game.core import movement as geo
from game.core.scenario import Director, S

B = config("balance")
SKILLS = ("sweep", "empower", "blink", "zone")
TOOLS = {
    "infinite": False,
    "instant": False,
    "unlimited": False,
    "phantom": False,
    "count": 3,
    "threshold": 3,
}
LESSONS = (
    "move",
    "hit",
    "threshold",
    "sweep",
    "empower",
    "blink",
    "zone",
    "energy",
    "phantom",
    "finish",
)


def rank(score):
    return next(row[1:] for row in reversed(B["ranks"]) if score >= row[0])


def eligible(p):
    return (
        p["simulated"]
        and p["auto_managed"]
        and not p["needs_er"]
        and p["level"] != 1
        and p["status"]
        in (
            "triage",
            "triaging",
            "waiting",
            "called",
            "consulting",
            "wait_bed",
            "bed",
            "recovery",
            "bed_reserved",
            "bay_reserved",
            "room_reserved",
        )
        and (not p["ambulance"] or p.get("ambulance_triaged"))
    )


class Engine:
    def __init__(self, mode, seed=43, hospital=None, chapter=0):
        self.mode, self.seed, self.chapter = mode, seed, chapter
        self.t = self.score = self.step = self.seq = 0
        self.ended = self.phantom = self.paused = False
        self.pos, self.aim, self.path = (18, 49), (12, 30), []
        self.ep = B["energy"]
        self.cd = dict.fromkeys(("attack", *SKILLS), 0)
        self.used = self.cd.copy()
        self.buff = {}
        self.locked = None
        self.swing = None
        self.lock = self.held = 0
        self.tools = TOOLS.copy()
        self.targets, self.active, self.shields, self.marks = {}, {}, {}, {}
        self.logs, self.effects, self.points, self.outcomes = [], [], {}, []
        self.origin_ms = 0
        self.director = Director(hospital, seed, chapter) if hospital else None
        if self.director:
            self.origin_ms = hospital.state["clock_ms"]
            if not chapter:
                self.sync(hospital.state)
        elif self.training:
            self.dummies()
        if mode == "exam":
            self.note("phase", S["phases"][0][1])

    @property
    def training(self):
        return self.mode in ("tutorial", "practice")

    def note(self, kind, text):
        self.seq += 1
        self.logs.insert(0, [self.seq, round(self.t, 2), kind, text])
        del self.logs[45:]

    def fx(self, kind, pos, value=None):
        self.seq += 1
        self.effects.append([self.seq, self.t, kind, pos, value])

    def dummies(self):
        self.targets.clear()
        self.marks.clear()
        for i, pos in enumerate(
            [(13, 49), (19, 49), (12, 35), (32, 34), (50, 34)][: self.tools["count"]]
        ):
            self.targets[i + 1] = {
                "pos": pos,
                "level": 3,
                "code": f"T{i + 1}",
                "limit": self.tools["threshold"],
            }

    def sync(self, s):
        tasks = {task["id"]: task for task in s["tasks"]}
        handoffs = {t["patient_id"] for t in tasks.values() if t["handoff"] and t["status"] != "done"}
        self.targets = {}
        for p in s["patients"]:
            i, level = p["id"], p["initial_level"]
            if not eligible(p) or i in handoffs or (p["emergency_state"] and i not in self.active):
                continue
            self.targets[i] = {
                "pos": geo.patient_position(p, s),
                "level": level,
                "code": p["code"],
                "limit": B["levels"][level - 1][0] if level else 1,
            }
        for i, (task_id, deadline) in list(self.active.items()):
            task = tasks.get(task_id)
            if task and task["status"] == "done":
                finished = task.get("finished_ms", 0) - self.origin_ms
                self.resolve(i, "assessed" if finished <= deadline * 1000 else "bonus")
            elif i not in self.targets or not task:
                self.resolve(i, "cancelled")
            elif self.t >= deadline:
                self.resolve(i, "bonus")
        # The lone pending mark becomes one regular mark in place on first triage.
        self.marks = {i: n for i, n in self.marks.items() if i in self.targets}
        present = {p["id"] for p in s["patients"] if p["status"] != "discharged"}
        self.shields = {i: v for i, v in self.shields.items() if i in present and v > self.t}

    def resolve(self, i, outcome):
        task, _ = self.active.pop(i)
        self.outcomes.append([i, task, outcome, self.t])
        self.marks.pop(i, None)
        self.shields[i] = self.t + B["shield"]
        if outcome == "bonus":
            self.award(i, "bonus")
        else:
            label = "完成評估" if outcome == "assessed" else "挑戰取消"
            self.note("challenge", f"{self.points[i]['code']} · {label}")

    def award(self, i, kind):
        if self.ended:
            return
        target = self.targets[i]
        record = self.points.setdefault(
            i, {"level": target["level"], "code": target["code"], "base": 0, "bonus": 0}
        )
        if record[kind]:
            return
        value = B["levels"][record["level"] - 1][1 if kind == "base" else 2]
        record[kind] = value
        self.score += value
        self.fx("score", target["pos"], value)
        label = "開始挑戰" if kind == "base" else "挑戰達成"
        self.note("score", f"{target['code']} {label} +{value}")

    def mark(self, i, amount, basic):
        target = self.targets[i]
        if i in self.active or self.shields.get(i, 0) > self.t:
            return False
        if not target["level"] and (not basic or self.marks.get(i)):
            return False
        limit = target["limit"]
        self.marks[i] = min(limit, self.marks.get(i, 0) + amount)
        self.fx("hit", target["pos"], self.marks[i])
        if target["level"] and self.marks[i] >= limit:
            if self.training:
                self.lesson("threshold")
                self.fx("practice", target["pos"])
                self.marks.pop(i)
            else:
                task = self.director.h.challenge(i)
                if task is None:
                    self.marks[i] = limit - 1
                    self.note("error", "現場忙碌，挑戰未成立")
                    return False
                self.active[i] = (task, self.t + B["challenge"])
                self.award(i, "base")
        return True

    def gift(self, index):
        if index == 1:
            self.ep = min(B["energy"], self.ep + S["supply"])
        if index in (2, 3):
            self.buff["discount" if index == 2 else "speed"] = self.t + S["buffSeconds"]
        self.note(
            "king",
            [
                "別忘了，等候越久，順位越高。",
                f"冥界補給 +{S['supply']} EP",
                "靈魂共鳴 · 技能消耗降低",
                "冥界祝福 · 移動加速",
            ][index],
        )

    def attack(self):
        if self.cd["attack"] > self.t or self.lock > self.t:
            return False
        normal = B["attack"]
        stats = B["zone"]["attack"] if "zone" in self.buff else normal
        reach = normal["range"] * stats.get("scale", 1)
        self.cd["attack"] = self.t + stats["cd"]
        self.lock = self.t + stats["windup"] + stats["recovery"]
        self.locked = (self.pos, self.aim, reach, normal["arc"], self.t + stats["windup"])
        self.swing = (self.locked[-1], self.pos, self.aim, reach, stats["marks"])
        self.used["attack"] += 1
        self.fx("attack", self.pos, [self.aim, reach, stats["windup"], stats["recovery"]])
        return True

    def impact(self):
        _, origin, aim, reach, amount = self.swing
        self.swing = None
        hit = False
        empowered = "empower" in self.buff
        angle = math.cos(math.radians(self.locked[3] / 2))
        dx, dy = (aim[0] - origin[0]) * 1.6, aim[1] - origin[1]
        if not dx and not dy:
            dx = 1
        for i, target in self.targets.items():
            x, y = target["pos"]
            length = geo.distance(origin, (x, y))
            dot = dx * (x - origin[0]) * 1.6 + dy * (y - origin[1])
            if length <= reach and dot >= angle * math.hypot(dx, dy) * length:
                hit |= self.mark(i, amount + (B["empower"]["bonus"] if empowered else 0), True)
        if hit:
            self.buff.pop("empower", None)
            self.lesson("hit")

    def cast(self, skill, target):
        spec = B[skill]
        cost = spec["cost"] * (S["discount"] if "discount" in self.buff else 1)
        if self.cd[skill] > self.t or self.ep < cost:
            return False
        if skill == "zone" and not self.tools["unlimited"] and self.used[skill] >= spec["limit"]:
            return False
        if skill == "blink":
            if not geo.valid(target):
                return False
            end = geo.blink(self.pos, target, spec["range"], self.phantom)
            if geo.distance(end, self.pos) < 0.01:
                return False
            self.fx("trail", self.pos, end)
            self.pos, self.path = end, []
        if skill == "sweep":
            for i, p in self.targets.items():
                if geo.distance(self.pos, p["pos"]) <= spec["range"]:
                    self.mark(i, spec["marks"], False)
        if "duration" in spec:
            self.buff[skill] = self.t + spec["duration"]
        if not self.tools["infinite"]:
            self.ep -= cost
        self.cd[skill] = self.t + (0 if self.tools["instant"] else spec["cd"])
        self.used[skill] += 1
        self.fx(skill, self.pos)
        self.lesson(skill)
        return True

    def lesson(self, action):
        if self.mode != "tutorial" or action != LESSONS[self.step]:
            return
        self.step += 1
        self.ep = B["energy"]
        self.cd = dict.fromkeys(self.cd, 0)
        self.held = 0
        if self.step == len(LESSONS):
            self.practice()
        elif self.step == 2:
            self.tools["threshold"] = 2
            for p in self.targets.values():
                p["limit"] = 2
        elif self.step == 6:
            self.used["zone"] = 0

    def practice(self):
        elapsed = self.t
        sequence = self.seq
        self.__init__("practice")
        self.t, self.seq = elapsed, sequence

    def tool(self, name, value):
        if name == "defaults":
            self.practice()
        elif name == "resetEP":
            self.ep = B["energy"]
        elif name == "resetCD":
            self.cd = dict.fromkeys(self.cd, 0)
        elif name == "resetMarks":
            self.marks.clear()
        elif name in TOOLS and type(value) is type(TOOLS[name]):
            if name in ("count", "threshold"):
                if not (1 + (name == "threshold") <= value <= 5):
                    return False
                self.tools[name] = value
                self.dummies()
            else:
                self.tools[name] = value
                if name == "phantom":
                    self.phantom = value
                    self.path.clear()
                    if not value:
                        self.pos = geo.legal(self.pos)[0]
                if name == "infinite":
                    self.ep = B["energy"]
                if name == "instant":
                    self.cd.update(dict.fromkeys(SKILLS, 0))
        else:
            return False
        return True

    def input(self, action, point=None, value=None):
        if self.ended or self.paused or self.chapter:
            return False
        if action == "release":
            self.held = 0
            return True
        if action in ("move", "attack", "hold"):
            if not geo.valid(point):
                return False
            self.aim = tuple(point)
            if action == "move":
                self.path = geo.route(self.pos, self.aim, self.phantom)
                return True
            if action == "hold" and self.held <= self.t:
                return False
            self.held = self.t + 0.85
            return self.attack()
        if action in SKILLS:
            return self.cast(action, point)
        if action == "tool" and self.mode == "practice" and isinstance(point, str):
            return self.tool(point, value)
        if self.mode == "tutorial":
            if action == "skip":
                self.practice()
                return True
            if self.step >= 7 and action == LESSONS[self.step]:
                if action == "phantom":
                    self.phantom = True
                self.lesson(action)
                return True
        return False

    def advance(self, until):
        if self.ended or self.paused:
            return
        if self.mode == "exam":
            until = min(until, B["round"])
        # Split at all rule boundaries, even when a delayed frame spans several.
        while self.t < until:
            ends = [until, *self.buff.values()]
            if self.director:
                ends.append((self.director.tick + 1) / 4)
            if self.swing:
                ends.append(self.swing[0])
            if self.held > self.t:
                ends.append(self.cd["attack"])
            ends += [self.lock, B["awakening"]]
            ends.extend(deadline for _, deadline in self.active.values())
            now = min(t for t in ends if t > self.t)
            dt = now - self.t
            if self.path and self.t >= self.lock:
                factor = B["finalSpeed"] if self.phantom else B["normalSpeed"]
                if "speed" in self.buff:
                    factor *= S["speed"]
                # Integrate cubic speed decay exactly across the interval.
                travel = dt
                if "blink" in self.buff:
                    left = self.buff["blink"] - self.t
                    travel += (
                        (B["blink"]["speed"] - 1)
                        * (left**4 - (left - dt) ** 4)
                        / (4 * B["blink"]["duration"] ** 3)
                    )
                before = self.pos
                self.pos = geo.advance(before, self.path, travel * factor * 62 / B["walkSeconds"])
                if before != self.pos:
                    self.lesson("move")
            self.t = now
            if self.mode == "exam" and now >= B["round"]:
                self.ended = True
                self.phantom = False
                self.path.clear()
                self.buff.clear()
                for i, (task, _) in self.active.items():
                    self.outcomes.append([i, task, "unfinished", self.t])
                self.active.clear()
                self.shields.clear()
                self.marks.clear()
                self.targets.clear()
                self.swing = None
                self.held = 0
                self.effects.clear()
                return
            self.effects = [e for e in self.effects if now - e[1] < 1.6]
            self.ep = min(B["energy"], self.ep + dt * B["regen"])
            self.buff = {k: v for k, v in self.buff.items() if v > now}
            if self.mode == "exam" and not self.phantom and now >= B["awakening"]:
                self.phantom = True
                self.path = self.path[-1:]
                self.note("awaken", "最後三十秒！解放心魂，穿過高牆。")
            if self.director and now >= (self.director.tick + 1) / 4:
                state = self.director.step(self)
                if not self.chapter:
                    self.sync(state)
            for i, (_, deadline) in list(self.active.items()):
                if now >= deadline:
                    self.resolve(i, "bonus")
            if self.swing and now >= self.swing[0]:
                self.impact()
            if self.held > now:
                self.attack()

    def snapshot(self):
        return {
            "mode": self.mode,
            "seed": self.seed,
            "chapter": self.chapter,
            "t": self.t,
            "ended": self.ended,
            "phase": self.director.phase if self.director else "",
            "paused": self.paused,
            "phantom": self.phantom,
            "pos": self.pos,
            "path": self.path,
            "locked": self.locked if self.swing else None,
            "ep": self.ep,
            "cd": self.cd,
            "buff": self.buff,
            "used": self.used,
            "score": self.score,
            "rank": rank(self.score),
            "step": self.step,
            "stats": self.director.stats if self.director else {},
            "tools": self.tools,
            "logs": self.logs,
            "effects": self.effects,
            "targets": self.targets,
            "marks": self.marks,
            "active": self.active,
            "shields": self.shields,
            "points": self.points if self.ended else {},
            "outcomes": self.outcomes if self.ended else [],
        }
