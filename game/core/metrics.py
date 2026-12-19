"""Bounded examination metrics sampled on the simulation clock."""


class Metrics:
    def __init__(self, s):
        self.duration = dict.fromkeys(("GREEN", "YELLOW", "RED"), 0)
        self.timeline = []
        self.busy = {}
        self.ticks = 0
        self.load_total = 0
        self.discharged = set()
        self.before = self.departed(s)
        self.baseline = (
            s["statistics"]["preempted"],
            s["performance"]["resumed"],
            s["performance"]["visits_done"],
        )
        self.summoned = {}
        self.sos = set()
        self.interruptions = set()
        self.backlog = 0
        self.sample(s)

    @staticmethod
    def departed(s):
        return {p["id"] for p in s["care_archive"] + s["patients"] if p["status"] == "discharged"}

    def sample(self, s):
        load = s["resource_load"]
        if self.ticks % 4 == 0:
            self.timeline.append(load["state"][0])
        self.duration[load["state"]] += 0.25
        self.ticks += 1
        self.load_total += load["score"]
        for name, r in load["resources"].items():
            if r["enabled"]:
                self.busy[name] = self.busy.get(name, 0) + r["used"] / r["enabled"]
        room = next((r for r in s["resources"] if r["location"] == "OR01"), None)
        if room:
            self.busy["or"] = self.busy.get("or", 0) + int(bool(room["patient_id"]))
        self.discharged.update(self.departed(s) - self.before)
        for p in s["patients"]:
            if p["id"] in self.summoned:
                self.summoned[p["id"]] = p["status"]
        for task in s["tasks"]:
            if task["id"] in self.sos and task["preempted_task"]:
                self.interruptions.add((task["id"], task["preempted_task"]))
        q = s["event_queue"]
        self.backlog = max(self.backlog, q["enqueued"] - q["processed"])

    def report(self, s):
        waits = [r["wait_seconds"] for r in s["clinic_schedule"]["queues"]["general"]]
        return {
            "meanLoad": round(self.load_total / self.ticks, 2),
            "timeline": "".join(self.timeline),
            "duration": self.duration,
            "utilization": {k: round(100 * v / self.ticks, 1) for k, v in self.busy.items()},
            "final": s["resource_load"]["state"],
            "discharged": len(self.discharged),
            "waiting": len(waits),
            "mean": round(sum(waits) / len(waits), 1) if waits else None,
            "longest": max(waits, default=None),
            "summoned": list(self.summoned.values()),
            "related": len(self.interruptions),
            "backlog": self.backlog,
        }
