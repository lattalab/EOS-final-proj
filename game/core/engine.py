"""One authoritative ruleset for score attack, lessons and practice."""

import math

from game.adapter.hospital import config
from game.core import movement as geo
from game.core.briefing import Briefing
from game.core.scenario import STORY, Director, S

B = config("balance")
DIALOGUE = config("dialogue")
SKILLS = ("sweep", "empower", "blink", "zone")
HARVESTED = {"protected": "已收割", "harvested": True}
TOOLS = {
    "infinite": False,
    "instant": False,
    "phantom": False,
    "count": 3,
    "level": 3,
}
LESSONS = ("move", "hit", "threshold", "decay", "switch", "sweep", "empower",
           "blink", "zone", "combo", "rescue", "powers", "phantom")
LESSON_SKILLS = {"sweep": ("sweep",), "empower": ("empower",), "blink": ("blink",),
                 "zone": ("zone",), "combo": ("sweep", "empower"), "rescue": SKILLS}


def rank(score):
    return next(row[1:] for row in reversed(B["ranks"]) if score >= row[0])


def protection(p):
    # A protected scheduler resource is independent of combat eligibility.
    return "SOS 評估中" if p["emergency_state"] else ""


def blink_travel(start, end):
    """Integrate the piecewise linear speed curve across any frame boundaries."""
    curve = B["blink"]["curve"]
    total = 0
    for (a, low), (b, high) in zip(curve, curve[1:]):
        left, right = max(a, start), min(b, end)
        if right > left:
            midpoint = ((left + right) / 2 - a) / (b - a)
            total += (right - left) * (low + (high - low) * midpoint)
    return total


class Engine:
    def __init__(self, mode, seed=43, hospital=None, chapter=0, power="disturb"):
        self.mode, self.seed, self.chapter = mode, seed, chapter
        self.t = self.score = self.step = self.seq = 0
        self.lesson_ready = False
        self.combo = 0
        self.combo_target = self.demo_until = None
        self.ended = self.phantom = self.paused = False
        self.pos = (50, 49) if mode in ("exam", "lab") else (18, 49)
        self.aim, self.path = (12, 30), []
        self.ep = B["energy"]
        self.cd = dict.fromkeys(("attack", *SKILLS), 0)
        self.used = self.cd.copy()
        self.buff = {}
        self.stick_until = 0
        self.stick = (0, 0)
        self.touch = False
        self.heading = None
        self.blink_aim = None
        self.locked = None
        self.swing = None
        self.lock = self.held = 0
        self.tools = TOOLS.copy()
        self.targets, self.active, self.shields, self.damage = {}, {}, {}, {}
        self.logs, self.effects, self.points, self.outcomes = [], [], {}, []
        self.hits = 0
        self.streak_id, self.streak = None, 0
        self.deferred = {}
        self.struck = set()
        self.total_damage = self.skill_damage = 0
        self.walked = self.blinked = 0
        self.last_power = None
        self.power = power if mode in ("exam", "lab") else None
        self.power_at = B["powers"][power]["interval"] if self.power else 0
        self.triggers = self.successes = self.warning = 0
        self.origin_ms = 0
        self.director = Director(hospital, seed, chapter) if hospital else None
        self.brief = Briefing(self.director, STORY[chapter - 1]) if chapter else None
        if self.director:
            self.origin_ms = hospital.state["clock_ms"]
            if mode == "lab":
                self.director.phase = "權能試驗"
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
        del self.effects[:-100]

    def dummies(self):
        self.targets.clear()
        self.damage.clear()
        for i, pos in enumerate(
            [(13, 49), (19, 49), (12, 35), (32, 34), (50, 34)][: self.tools["count"]]
        ):
            self.targets[i + 1] = {
                "pos": pos,
                "level": (2 if self.step <= 2 else 4) if self.mode == "tutorial" else self.tools["level"],
                "code": f"T{i + 1}",
                "protected": "",
            }

    def sync(self, s):
        tasks = {task["id"]: task for task in s["tasks"]}
        self.targets = {}
        for p in s["patients"]:
            i, level = p["id"], p["initial_level"]
            if p["status"] == "discharged" or not p["simulated"] or not p["auto_managed"]:
                continue
            self.targets[i] = {
                "pos": geo.patient_position(p, s),
                "level": level,
                "code": p["code"],
                "protected": protection(p),
                "scored": i in self.points,
            }
            if self.points.get(i, {}).get("bonus"):
                self.targets[i].update(HARVESTED)
        for i, (task_id, deadline) in list(self.active.items()):
            task = tasks.get(task_id)
            if i not in self.targets:
                self.resolve(i, "cancelled")
            elif task and task["status"] == "done":
                finished = task.get("finished_ms", 0) - self.origin_ms
                self.resolve(i, "assessed" if finished <= deadline * 1000 else "bonus", finished / 1000)
            elif not task:
                self.resolve(i, "cancelled")
            elif self.t >= deadline:
                self.resolve(i, "bonus")
        # A handoff may already own the request. Retry only on a fresh Core
        # snapshot, never award a player for a task someone else created.
        for i, (retry, expires) in list(self.deferred.items()):
            if i not in self.targets or self.t >= expires:
                del self.deferred[i]
                self.damage.pop(i, None)
                if i in self.targets:
                    self.note("challenge", self.targets[i]["code"] + " · 暫緩到期，未計分")
            elif self.t >= retry and not self.targets[i]["protected"]:
                self.request_assessment(i, expires)
        # Damage survives triage changes and transport.
        self.damage = {i: n for i, n in self.damage.items() if i in self.targets}
        present = {p["id"] for p in s["patients"] if p["status"] != "discharged"}
        self.shields = {i: v for i, v in self.shields.items() if i in present and v > self.t}

    def request_assessment(self, i, expires=None):
        task = self.director.h.challenge(i)
        if task is None:
            if expires is None:
                self.note("challenge", self.targets[i]["code"] + " · 等待安全交接，尚未計分")
            self.deferred[i] = self.t + 1, expires or self.t + B["challenge"]
            return
        self.deferred.pop(i, None)
        self.active[i] = (task, self.t + B["challenge"])
        self.award(i, "base")

    def resolve(self, i, outcome, finished=None):
        task, _ = self.active.pop(i)
        self.outcomes.append([i, task, outcome, self.t])
        self.damage.pop(i, None)
        if outcome == "assessed":
            self.shields[i] = (self.t if finished is None else finished) + B["shield"]
        if i in self.targets:
            self.fx(outcome, self.targets[i]["pos"])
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
        value = B["levels"][record["level"]][0 if kind == "base" else 1]
        record[kind] = value
        target["scored"] = True
        if kind == "bonus":
            # Keep the hospital actor and its care intact, including this tick.
            target.update(HARVESTED)
        self.score += value
        self.fx("score", target["pos"], value)
        label = "危機" if kind == "base" else "靈魂收割"
        self.note("score", f"{target['code']} {label} +{value}")

    def protection(self, i):
        if i not in self.targets:
            return "已離場"
        if self.points.get(i, {}).get("bonus"):
            return HARVESTED["protected"]
        if i in self.deferred:
            return "等待交接"
        if reason := self.targets[i]["protected"]:
            return reason
        if i in self.active:
            return "SOS"
        if self.shields.get(i, 0) > self.t:
            return "保護期"

    def decay(self, i):
        return B["decay"][min(self.streak, len(B["decay"]) - 1)] if i == self.streak_id else 1

    def hit(self, i, base, *, skill=False, rate=1):
        if self.ended or i not in self.targets:
            return False
        target = self.targets[i]
        if reason := self.protection(i):
            self.fx(
                "protected",
                target["pos"],
                reason,
            )
            return False
        amount = round(base * B["multipliers"][target["level"]] * rate)
        amount = min(B["hp"] - self.damage.get(i, 0), amount)
        self.damage[i] = self.damage.get(i, 0) + amount
        self.struck.add(i)
        self.total_damage += amount
        if skill:
            self.skill_damage += amount
        self.fx("hit", target["pos"], amount)
        if self.damage[i] >= B["hp"]:
            if self.exercise == "rescue" and self.demo_until is None:
                # A dummy demonstration uses the real damage, timer and shield
                # paths, with no claim that a hospital accepted an event.
                self.active[i] = (0, self.t + B["challenge"])
                self.demo_until = self.t + 3
                self.award(i, "base")
            elif self.training or self.mode == "lab":
                self.lesson("threshold")
                self.fx("practice", target["pos"])
                self.damage.pop(i)
            else:
                self.request_assessment(i)
        return True

    def passive(self):
        spec = B["powers"][self.power]
        if self.t < self.power_at:
            if self.power_at - self.t <= 3 and self.warning != self.power_at:
                self.warning = self.power_at
                self.note("warning", spec["label"] + " 即將發動")
            return
        self.power_at += spec["interval"]
        self.triggers += 1
        count = self.director.activate(self, spec["count"])
        self.last_power = count
        self.successes += count
        self.note("passive", f"{spec['label']} · 成功 {count} 次")

    def gift(self, index):
        if index == 1:
            self.ep = min(B["energy"], self.ep + S["supply"])
        if index in (2, 3):
            self.buff["discount" if index == 2 else "speed"] = self.t + S["buffSeconds"]
        self.note(
            "king",
            DIALOGUE["gifts"][index],
        )

    def reach(self):
        scale = B["zone"]["attack"]["scale"] if "zone" in self.buff else 1
        return B["attack"]["range"] * scale

    def attack(self):
        if self.cd["attack"] > self.t or self.lock > self.t:
            return False
        normal = B["attack"]
        stats = B["zone"]["attack"] if "zone" in self.buff else normal
        reach = self.reach()
        self.cd["attack"] = self.t + stats["cd"]
        self.lock = self.t + stats["windup"] + stats["recovery"]
        self.miss_at = self.t + min(stats["cd"], normal["miss"])
        if self.touch:
            self.first_target, self.no_target = self.nearest(reach)
            if self.first_target is not None:
                self.aim = self.targets[self.first_target]["pos"]
        self.locked = (
            self.pos,
            self.aim,
            reach,
            360 if self.touch else normal["arc"],
            self.t + stats["windup"],
        )
        self.swing = (
            self.locked[-1],
            self.pos,
            self.aim,
            reach,
            normal["damage"] * (1 + stats.get("bonus", 0)),
        )
        if not self.touch:
            self.first_target = self.selection(at_start=True)[0]
        self.first_position = self.targets[self.first_target]["pos"] if self.first_target is not None else None
        self.used["attack"] += 1
        self.fx("attack", self.pos, [self.aim, reach, stats["windup"], stats["recovery"]])
        return True

    def candidate(self):
        return self.selection()[0]

    def nearest(self, reach):
        # Linear scan. Stable IDs break exact ties independently of board order.
        best = shield = None
        outside = False
        for i, target in self.targets.items():
            key = (geo.distance(self.pos, target["pos"]), i)
            reason = self.protection(i)
            if key[0] > reach:
                outside |= not reason
            elif reason:
                if shield is None or key < shield[0]:
                    shield = key, reason
            elif best is None or key < best:
                best = key
        if best is not None:
            return best[1], ""
        if shield:
            return None, shield[1]
        return None, "超出距離" if outside else "無合法目標"

    def selection(self, at_start=False):
        # The locked arc also preserves the input mode for an in-flight strike.
        if self.swing and self.locked[3] == 360:
            i = self.first_target
            if i is None:
                return None, self.no_target
            if i not in self.targets:
                return None, "目標已離場"
            if reason := self.protection(i):
                return None, reason
            if geo.distance(self.pos, self.targets[i]["pos"]) > self.locked[2]:
                return None, "目標已離開範圍"
            return i, ""
        if self.touch and not self.swing:
            return self.nearest(self.reach())
        # Desktop locks only the sector. Sample live positions again at impact.
        if self.swing:
            origin, aim, reach, arc = self.locked[:4]
        else:
            origin, aim = self.pos, self.aim
            reach, arc = self.reach(), B["attack"]["arc"]
        dx, dy = (aim[0] - origin[0]) * 1.6, aim[1] - origin[1]
        if not dx and not dy:
            dx = 1
        best = shield = None
        nearby = aligned = False
        half = math.radians(arc / 2)
        for i, target in self.targets.items():
            x, y = target["pos"]
            x, y = (x - origin[0]) * 1.6, y - origin[1]
            length = math.hypot(x, y)
            angle = math.atan2(abs(dx * y - dy * x), dx * x + dy * y) if length else 0
            key = (angle, length, i)
            reason = self.protection(i)
            if length <= reach and angle <= half:
                if reason:
                    if shield is None or key < shield[0]:
                        shield = (key, reason)
                elif best is None or key < best:
                    best = key
            elif not reason:
                nearby |= length <= reach
                aligned |= angle <= half
        if best is not None:
            return best[2], ""
        if not at_start and self.swing and self.first_target in self.targets:
            i = self.first_target
            if reason := self.protection(i):
                return None, reason
            if self.targets[i]["pos"] != self.first_position:
                return None, "前搖中目標移出"
        if shield:
            return None, shield[1]
        if nearby:
            return None, "近處目標在扇形外"
        if aligned:
            return None, "超出距離"
        return None, "無合法目標"

    def impact(self):
        _, origin, aim, reach, amount = self.swing
        target, reason = self.selection()
        self.swing = None
        bonus = B["attack"]["damage"] * B["empower"]["bonus"] if "empower" in self.buff else 0
        enhanced = bool(bonus or amount != B["attack"]["damage"])
        rate = 1 if enhanced else self.decay(target)
        if target is not None and self.hit(target, amount + bonus, skill=enhanced, rate=rate):
            if self.exercise == "combo":
                if not enhanced:
                    self.combo_target, self.combo = target, 1
                elif bonus and self.combo == 3 and target == self.combo_target:
                    self.lesson("combo")
                else:
                    self.combo = 0
            if bonus:
                self.lesson("empower")
            if amount > B["attack"]["damage"]:
                self.lesson("zone")
            if not enhanced:
                if self.streak_id is not None and self.streak_id != target:
                    self.lesson("switch")
                if rate < 1:
                    self.lesson("decay")
                self.streak = self.streak + 1 if target == self.streak_id else 1
                self.streak_id = target
            self.buff.pop("empower", None)
            self.hits += 1
            self.lesson("hit")
        else:
            self.cd["attack"] = min(self.cd["attack"], self.miss_at)
            self.lock = min(self.lock, self.cd["attack"])
            self.fx(
                "miss",
                geo.mix(origin, aim, min(1, reach / max(geo.distance(origin, aim), 1e-8))), reason,
            )

    def lesson_allows(self, skill):
        return not self.exercise or skill in LESSON_SKILLS.get(self.exercise, ())

    def cast(self, skill, target):
        # Desktop, quick cast and confirmed touch landings all enter here.
        if not self.lesson_allows(skill):
            return False
        spec = B[skill]
        cost = spec["cost"] * (S["discount"] if "discount" in self.buff else 1)
        if self.cd[skill] > self.t or self.ep < cost:
            return False
        if skill == "blink":
            if not geo.valid(target):
                return False
            end = geo.blink(self.pos, target, spec["range"], self.phantom)
            if geo.distance(end, self.pos) < 0.01:
                return False
            self.blinked += geo.distance(self.pos, end)
            self.fx("trail", self.pos, end)
            self.pos, self.path = end, []
        if skill == "sweep":
            victims = set()
            for i, p in self.targets.items():
                if geo.distance(self.pos, p["pos"]) <= spec["range"]:
                    if self.hit(i, spec["damage"], skill=True):
                        victims.add(i)
            if len(victims) >= 2:
                self.lesson("sweep")
            if self.exercise == "combo":
                self.combo = 2 if self.combo == 1 and self.combo_target in victims else 0
        if skill == "empower" and self.exercise == "combo":
            self.combo = 3 if self.combo == 2 else 0
        if "duration" in spec:
            self.buff[skill] = self.t + spec["duration"]
        if not self.tools["infinite"]:
            self.ep -= cost
        self.cd[skill] = self.t + (0 if self.tools["instant"] else spec["cd"])
        self.used[skill] += 1
        self.fx(skill, self.pos)
        return True

    @property
    def exercise(self):
        return LESSONS[self.step] if self.mode == "tutorial" else None

    def lesson(self, action):
        if self.exercise == action:
            self.lesson_ready = True
            self.held = 0

    def teach(self, step):
        if step == len(LESSONS):
            self.practice()
            return
        # Rebuild only the Core-free drill. A retry must not inherit a swing,
        # skill cooldown or a practice shield from another exercise.
        elapsed, sequence, touch, heading = self.t, self.seq, self.touch, self.heading
        previous = self.streak_id, self.streak
        self.__init__("tutorial")
        self.step = step
        self.t, self.seq, self.touch, self.heading = elapsed, sequence, touch, heading
        self.dummies()
        if self.exercise == "switch":
            self.streak_id, self.streak = previous
        self.phantom = self.exercise == "phantom"
        self.lesson_ready = self.exercise == "powers"

    def practice(self):
        elapsed = self.t
        sequence = self.seq
        touch = self.touch
        self.__init__("practice")
        self.touch = touch
        self.t, self.seq = elapsed, sequence

    def tool(self, name, value):
        if name == "defaults":
            self.practice()
        elif name == "resetEP":
            self.ep = B["energy"]
        elif name == "resetCD":
            self.cd = dict.fromkeys(self.cd, 0)
        elif name == "resetMarks":
            self.damage.clear()
        elif name in TOOLS and type(value) is type(TOOLS[name]):
            if name in ("count", "level"):
                if not (int(name == "count") <= value <= 5):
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
        if self.ended or self.chapter:
            return False
        if action == "touch" and type(value) is bool:
            if self.touch != value:
                self.touch = value
                self.held = self.stick_until = 0
                self.heading = self.blink_aim = None
            return True
        if self.paused:
            return False
        if action == "stick":
            if not geo.valid(point) or any(abs(v) > 1 for v in point):
                return False
            self.path.clear()
            self.stick = tuple(point)
            if any(point):
                norm = math.hypot(*point)
                self.heading = (point[0] / norm / 1.6, point[1] / norm)
            self.stick_until = self.t + .35 if any(point) else 0
            return True
        if action == "quickBlink" and self.touch:
            if not self.heading:
                return False
            return self.cast("blink", [x + d * B["blink"]["range"] for x, d in zip(self.pos, self.heading)])
        if action == "confirmBlink" and self.touch:
            if self.blink_aim is None or not geo.valid(point):
                return False
            # Do not silently shift a confirmed point if walking changed its legality.
            if geo.distance(self.pos, point) > B["blink"]["range"] + 1e-7:
                return False
            if geo.distance(point, geo.blink(self.pos, point, B["blink"]["range"], self.phantom)) > 1e-7:
                return False
            return self.cast("blink", point)
        if action == "landing":
            self.blink_aim = tuple(point) if geo.valid(point) else None
            return point is None or self.blink_aim is not None
        if action == "release":
            self.held = 0
            return True
        if action in ("move", "aim", "attack", "hold"):
            if self.touch and action in ("attack", "hold") and point is None:
                point = self.aim
            if not geo.valid(point):
                return False
            self.aim = tuple(point)
            if action == "aim":
                return True
            if action == "move":
                self.stick_until = 0
                self.path = geo.route(self.pos, self.aim, self.phantom)
                return True
            if action == "hold" and self.held <= self.t:
                return False
            self.held = self.t + 0.55
            return self.attack()
        if action in SKILLS:
            return self.cast(action, point)
        if action == "tool" and self.mode == "practice" and isinstance(point, str):
            return self.tool(point, value)
        if self.mode == "tutorial":
            if action == "skip":
                self.practice()
                return True
            if value == self.step:
                if action == "lessonNext" and self.lesson_ready:
                    self.teach(self.step + 1)
                    return True
                if action == "lessonPrev" and self.step:
                    self.teach(self.step - 1)
                    return True
                if action == "retry":
                    self.teach(self.step)
                    return True
        return False

    def advance(self, until):
        if self.ended or self.paused:
            return
        if self.brief:
            if self.brief.ready:
                if self.brief.index < self.brief.seek and not self.brief.error:
                    self.brief.next()
                return
            if self.brief.index < self.brief.seek:
                until = self.t + 1
        if self.mode in ("exam", "lab"):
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
            ends += [self.lock, self.stick_until, B["awakening"]]
            if self.power and self.director:
                ends += [self.power_at, self.power_at - 3]
            if self.demo_until:
                ends.append(self.demo_until)
            ends.extend(deadline for _, deadline in self.active.values())
            now = min(t for t in ends if t > self.t)
            dt = now - self.t
            if (self.path or self.stick_until > self.t) and self.t >= self.lock:
                factor = B["finalSpeed"] if self.phantom else B["normalSpeed"]
                if "speed" in self.buff:
                    factor *= S["speed"]
                travel = dt
                if "blink" in self.buff:
                    elapsed = B["blink"]["duration"] - (self.buff["blink"] - self.t)
                    travel = blink_travel(elapsed, elapsed + dt)
                start = before = self.pos
                amount = travel * factor * 62 / B["walkSeconds"]
                if self.stick_until > self.t:
                    self.pos = geo.steer(before, self.stick, amount, self.phantom)
                else:
                    # Count route legs, including corners crossed within a frame.
                    legs = len(self.path)
                    path = self.path[:]
                    self.pos = geo.advance(before, self.path, amount)
                    for corner in path[:legs - len(self.path)]:
                        self.walked += geo.distance(before, corner)
                        before = corner
                self.walked += geo.distance(before, self.pos)
                if start != self.pos:
                    self.lesson("move")
                    self.lesson("phantom")
            self.t = now
            if self.mode in ("exam", "lab") and now >= B["round"]:
                if self.mode == "lab":
                    self.director.h.close()
                    self.practice()
                    return
                self.ended = True
                if self.director:
                    # Both runs use [0, round). Finish the final interval without
                    # sampling a new interval or scoring events at the cutoff.
                    self.director.stats.update(self.director.metrics.report(self.director.h.state))
                    self.director.h.refresh("EXPERIMENT", "step", 1)
                self.phantom = False
                self.path.clear()
                self.buff.clear()
                for i, (task, _) in self.active.items():
                    self.outcomes.append([i, task, "unfinished", self.t])
                self.active.clear()
                self.deferred.clear()
                self.shields.clear()
                self.damage.clear()
                self.targets.clear()
                self.swing = None
                self.held = 0
                self.effects.clear()
                return
            self.effects = [e for e in self.effects if now - e[1] < 1.6]
            self.ep = min(B["energy"], self.ep + dt * B["regen"])
            if self.exercise == "blink" and self.buff.get("blink", math.inf) <= now:
                self.lesson("blink")
            if self.demo_until and self.demo_until <= now:
                self.resolve(next(iter(self.active)), "assessed")
                self.demo_until = None
                self.lesson("rescue")
            self.buff = {k: v for k, v in self.buff.items() if v > now}
            if self.mode == "exam" and not self.phantom and now >= B["awakening"]:
                self.phantom = True
                self.path = self.path[-1:]
                self.note("awaken", DIALOGUE["awaken"])
            if self.director and now >= (self.director.tick + 1) / 4:
                state = self.director.step(self)
                if self.brief:
                    self.brief.elapsed += 0.25
                    self.brief.observe(state)
                    if self.brief.ready:
                        return
                else:
                    self.sync(state)
            if self.power and self.director:
                self.passive()
            for i, (_, deadline) in list(self.active.items()):
                if now >= deadline:
                    self.resolve(i, "bonus")
            if self.swing and now >= self.swing[0]:
                self.impact()
            if self.held > now:
                self.attack()

    def wire(self, include_log, include_board):
        packet = self.snapshot()
        if not include_log:
            packet.pop("logs")
        if not include_board and self.director and not self.ended:
            packet.pop("targets")
            packet.pop("stats")
        return packet

    def snapshot(self):
        landing = geo.blink(self.pos, self.blink_aim, B["blink"]["range"], self.phantom) if self.blink_aim else None
        preview = None if self.chapter or self.ended else self.candidate()
        return {
            "mode": self.mode,
            "seed": self.seed,
            "chapter": self.chapter,
            "brief": self.brief.snapshot() if self.brief else None,
            "t": self.t,
            "ended": self.ended,
            "phase": self.director.phase if self.director else "",
            "paused": self.paused,
            "phantom": self.phantom,
            "pos": self.pos,
            "path": self.path,
            "touch": self.touch,
            "heading": bool(self.heading),
            "landing": landing,
            "landingAim": self.blink_aim,
            "canBlink": bool(landing and self.lesson_allows("blink") and geo.distance(self.pos, landing) >= .01
                             and self.t >= self.cd["blink"] and self.ep >= B["blink"]["cost"] *
                             (S["discount"] if "discount" in self.buff else 1)),
            "aim": self.aim,
            "preview": preview,
            "decay": 1 if "zone" in self.buff or "empower" in self.buff else self.decay(preview),
            "deferred": list(self.deferred),
            "lastPower": self.last_power,
            "performance": dict(unique=len(self.struck), damage=self.total_damage, skill=self.skill_damage,
                                walked=round(self.walked, 1), blinked=round(self.blinked, 1)) if self.ended else None,
            "locked": self.locked if self.swing else None,
            "ep": self.ep,
            "cd": self.cd,
            "buff": self.buff,
            "used": self.used,
            "score": self.score,
            "rank": rank(self.score),
            "step": self.step,
            "lesson": ({"ready": self.lesson_ready, "name": self.exercise, "combo": self.combo,
                        "last": self.streak_id} if self.exercise else None),
            "stats": self.director.stats if self.director else {},
            "tools": self.tools,
            "logs": self.logs,
            "effects": self.effects,
            "targets": self.targets,
            "damage": self.damage,
            "hits": self.hits,
            "power": self.power,
            "powerAt": self.power_at,
            "triggers": self.triggers,
            "successes": self.successes,
            "active": self.active,
            "shields": self.shields,
            "points": self.points if self.ended else {},
            "outcomes": self.outcomes if self.ended else [],
        }
