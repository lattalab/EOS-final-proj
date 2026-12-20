"""Stop a presentation only on an observed Core state."""

from game.adapter.hospital import Rejected


class Briefing:
    def __init__(self, director, chapter):
        self.director = director
        self.steps = chapter["steps"]
        self.index = self.seek = 0
        self.ready = True
        self.focus = {}
        self.error = ""
        self.elapsed = 0
        self.original = self.urgent = None
        self.beds = {}
        self.waiting = self.aging = self.departing = None
        self.previous_jobs = {}
        self.started = director.h.state["simulation"]["clock_ms"]

    @property
    def mode(self):
        return self.steps[self.index]["mode"]

    @property
    def skipping(self):
        return not self.ready and self.mode == "time_skip"

    def next(self):
        if not self.ready or self.index + 1 >= len(self.steps):
            return
        self.index += 1
        self.elapsed = 0
        self.ready = False
        self.focus = {}
        self.error = ""
        h = self.director.h
        self.started = h.state["simulation"]["clock_ms"]
        incident = self.steps[self.index].get("incident")
        if incident:
            value = 0
            if incident == "review":
                value = next(
                    (
                        p["id"]
                        for p in h.state["patients"]
                        if p["observation"]["active"] and not p["emergency_state"]
                    ),
                    0,
                )
            try:
                h.present("incident", value, incident)
                self.director.version += 1
            except Rejected as error:
                self.error = "事件未成立 · " + str(error)
                self.ready = True
        if not self.error:
            self.observe(h.state)

    def observe(self, s):
        if self.ready:
            return
        kind, *args = self.steps[self.index]["condition"].split(":")
        people = s["patients"]
        queue = s["clinic_schedule"]["queues"]["general"]
        tasks = s["tasks"]
        lamp = s["resource_load"]["state"]
        ambulance = next((p for p in people if p["ambulance"]), None)
        found = None
        task = None
        match = False
        self.focus = {}
        if kind in ("er_full", "er_departing", "er_reassigned", "handoff"):
            beds = {r["location"]: r["patient_id"] for r in s["resources"]
                    if r["location"] in ("ER01", "ER02")}
            if kind == "er_full":
                self.beds = beds
                match = len(set(beds.values())) == 2 and all(beds.values())
            elif kind == "er_departing":
                found = next((p for p in people if p["status"] == "bed_reserved"
                              and beds.get(p["location"]) == p["id"]), None)
                if found:
                    self.departing = found["id"]
            else:
                stage = args[0] if args else "er_reserved"
                slot = next((k for k, v in beds.items()
                             if v == self.waiting and self.beds.get(k) != v), None)
                found = next((p for p in people if slot and p["id"] == self.waiting
                              and p["status"] == stage
                              and (kind != "handoff" or not p["trolley"])), None)
                if found:
                    self.focus["resource"] = slot
        elif kind in ("patient", "posture"):
            key = "status" if kind == "patient" else "posture"
            found = next(
                (
                    p
                    for p in people
                    if p[key] == args[0] and (kind != "posture" or p["status"] == "waiting")
                    and (self.director.chapter != 5 or p == ambulance)
                    and (self.director.chapter != 6 or args[0] != "moving_er" or p["id"] == self.waiting)
                ),
                None,
            )
        elif kind == "lying":
            found = next(
                (
                    p
                    for p in people
                    if p["posture"] == "lying"
                    and p["status"] in ("wait_er", "waiting")
                    and p["trolley"]
                ),
                None,
            )
        elif kind == "queue" or kind == "priority" and args:
            row = next(
                (
                    r
                    for r in queue
                    if r["level"] == (int(args[0]) if kind == "queue" else 5)
                    and (kind == "queue" or (r["effective_priority"] == int(args[0])
                         and (self.aging is None or self.aging == r["patient_id"])))
                ),
                None,
            )
            if row:
                if kind == "priority":
                    self.aging = row["patient_id"]
                found = next(p for p in people if p["id"] == row["patient_id"])
        elif kind == "priority":
            match = len(queue) > 1 and queue[0]["level"] == 2 and queue[-1]["level"] == 5
        elif kind == "called":
            found = next(
                (
                    p
                    for p in people
                    if p["initial_level"] == 2 and p["status"] in ("called", "consulting")
                ),
                None,
            )
        elif kind == "resource":
            match = any(r["location"] == args[0] for r in s["resources"])
            self.focus["resource"] = args[0]
        elif kind == "departed":
            found = next((p for p in people if p["status"] == "discharged"), None)
            match = bool(s["care_archive"])
        elif kind == "task":
            task = next(
                (
                    t
                    for t in tasks
                    if t["kind"] == args[0]
                    and (args[1] != "parking_cart" or t["id"] == self.original)
                    and (args[0] != "site" or not self.urgent or t["id"] == self.urgent)
                    and (t["status"] == args[1] if args[1] != "any" else t["status"] != "done")
                ),
                None,
            )
            if task and args[0] == "site":
                self.urgent = task["id"]
            if task and args[1] == "returning":
                self.original = task["id"]
        elif kind in ("preempt", "resume"):
            stages = ("suspended",) if kind == "preempt" else ("resuming", "returning", "done")
            task = next(
                (
                    t
                    for t in tasks
                    if t["id"] == self.original
                    and t["status"] in stages
                    and (kind == "preempt" or s["performance"]["resumed"])
                ),
                None,
            )
        elif kind == "ambulance":
            found = ambulance
        elif kind == "reception" and ambulance:
            task = next(
                (
                    t
                    for t in tasks
                    if t["id"] == ambulance.get("reception_task_id")
                    and t["status"] in ("en_route", "arrived", "picked_up")
                ),
                None,
            )
        elif (
            kind == "emergency"
            and ambulance
            and ambulance["ambulance_triaged"]
            and ambulance["initial_level"] == 1
        ):
            found = ambulance
        elif kind == "aftercare" and ambulance and ambulance["status"] == "recovery":
            found = ambulance
        elif kind == "review":
            found = next((p for p in people if p["follow_up"]), None)
        elif kind == "load":
            match = lamp == args[0]
            self.focus["resource"] = "led"
        elif kind == "drain":
            match = not s["simulation"]["auto_arrivals"] and s["simulation"]["burst_spawned"] >= 12
        elif kind == "recover":
            match = lamp != "RED"
        # Keep the stopping condition independent of the actor we can already
        # track while waiting for the next phase of this event.
        self.ready = bool(match or task or found)
        chapter = self.director.chapter
        if not self.ready:
            if chapter == 3:
                found = next((p for p in people if p["id"] == self.aging), None)
            elif chapter == 4:
                tracked = self.urgent if kind == "task" and args[0] == "site" else self.original
                task = next((t for t in tasks if t["id"] == tracked), None)
            elif chapter == 5:
                found = ambulance
                self.focus["resource"] = "AMB"
            elif chapter == 6:
                if kind == "er_departing":
                    found = next((p for p in people if p["id"] in self.beds.values()
                                  and p["status"] == "resuscitating"), None)
                else:
                    watch = self.departing if kind == "er_reassigned" else self.waiting
                    found = next((p for p in people if p["id"] == watch), None)
            elif chapter == 7:
                task = next((t for t in tasks if t["kind"] == (args[0] if kind == "task" else "aid")
                             and t["status"] != "done"), None)
                if not task:
                    found = next((p for p in people if p["observation"]["active"]), None)
            elif chapter in (1, 2):
                found = next((p for p in people if p["status"] in ("triage","triaging","waiting")), None)
        if chapter == 4:
            if kind == "resume" and task and task.get("nurse"):
                prior = self.previous_jobs.get(task["nurse"])
                if prior and prior != task["id"]:
                    self.focus["prior"] = prior
            for job in tasks:
                if job["status"] != "done" and job["nurse"] and job["id"] != self.original:
                    self.previous_jobs[job["nurse"]] = job["id"]
        if found:
            related = [t for t in tasks if t["patient_id"] == found["id"] and t["status"] != "done"]
            task = next((t for t in related if t["kind"] == "transport" and t["status"] != "returning"),
                        next((t for t in related if t["nurse"] and t["status"] != "returning"), None))
            doctor = (found.get("follow_up") or {}).get("doctor") or found.get("primary_doctor_id")
            self.focus.update(doctor=doctor, trolley=found.get("trolley"),
                              nurse=found.get("assigned_nurse_id"), resource=found.get("destination") or found["location"])
        if task:
            self.focus.update(
                task=task["id"],
                nurse=task["nurse"]
                or (f"N{task['suspended_nurse']:02d}" if task["suspended_nurse"] else None),
                code=task["patient"],
                trolley=task.get("trolley") or self.focus.get("trolley"),
                resource=task.get("destination") or task["location"],
                stage=task["status"],
                remaining=task["remaining_ms"],
            )
        if found:
            if self.ready and found["status"] == "wait_er":
                self.waiting = found["id"]
            self.focus.setdefault("resource", found["location"])
            self.focus.update(code=found["code"], stage=found["status"])
        if self.director.chapter == 4 and self.original and kind != "overview" and self.index < len(self.steps)-1:
            self.focus["interrupted"] = self.original
        if self.director.chapter in (2, 3) and queue:
            codes = {p["id"]: p["code"] for p in people}
            self.focus["queue"] = [f"{codes[r['patient_id']]} P{r['effective_priority']}" for r in queue[:4]]
        if chapter == 6 and kind in ("er_full","er_departing","er_reassigned"):
            self.focus["beds"] = list(self.beds)
        if not self.ready and self.elapsed >= 200:
            self.error = "這次尚未觀察到指定狀態，可重播或跳過。"
            self.ready = True

    def snapshot(self):
        return {
            "index": self.index,
            "mode": self.mode,
            "seconds": (self.director.h.state["simulation"]["clock_ms"] - self.started) / 1000,
            "ready": self.ready,
            "focus": self.focus,
            "error": self.error,
            "seek": self.seek,
        }
