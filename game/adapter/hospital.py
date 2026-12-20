"""Own one loopback-only EOS process. No GPIO, external server or shared scene."""

import json
import os
import secrets
import socket
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def config(name):
    return json.loads((ROOT / "config" / f"{name}.json").read_text(encoding="utf8"))


def build():
    source = ROOT.parent / "rpi"
    dest = ROOT / ".runtime" / "er-core"
    # The runtime image contains only the binary from the isolated build stage.
    if not source.exists() and dest.is_file():
        return dest
    dest.parent.mkdir(exist_ok=True)
    files = ["main.c", "scheduler.c", "keypad_filter.c", "led.c", "buzzer.c"]
    if not dest.exists() or any(
        p.stat().st_mtime > dest.stat().st_mtime
        for p in [*(source / f for f in files), *source.glob("*.h")]
    ):
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            binary = Path(tmp) / "er-core"
            subprocess.run(
                ["cc", "-std=c11", "-pthread", "-O2", *files, "-lm", "-o", binary],
                cwd=source,
                check=True,
            )
            binary.replace(dest)
    return dest


class Rejected(Exception):
    pass


class Hospital:
    def __init__(self):
        binary = build()
        self.key = secrets.token_hex(24)
        self.process = None
        for _ in range(3):
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                self.address = s.getsockname()
            env = {k: v for k, v in os.environ.items() if not k.startswith("ER_")}
            env.update(
                ER_BIND=self.address[0],
                ER_CORE_PORT=str(self.address[1]),
                ER_DEMO="1",
                ER_EXPERIMENT="1",
                ER_CORE_KEY=self.key,
                ER_LED_MODE="off",
                ER_DEMO_WALK_SECONDS=str(config("balance")["walkSeconds"]),
            )
            self.process = subprocess.Popen([binary], env=env, stdout=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if self.process.poll() is not None:
                        break
                    try:
                        self.state = self.call("STATE")
                        return
                    except (ConnectionRefusedError, Rejected):
                        time.sleep(0.02)
            except BaseException:
                self.close()
                raise
            self.close()
        raise RuntimeError("Core startup failed")

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def call(self, *fields):
        with socket.create_connection(self.address, timeout=2) as sock:
            sock.sendall(("\t".join(map(str, (self.key, *fields))) + "\n").encode())
            # Large snapshots can stall under CPU pressure. Wait for the same
            # response, since replaying a command could advance the Core twice.
            sock.settimeout(10)
            with sock.makefile("rb") as stream:
                reply = json.loads(stream.readline())
        if "error" in reply:
            raise Rejected(reply["error"])
        return reply

    def refresh(self, *command):
        self.state = self.call(*(command or ("STATE",)))
        return self.state

    def present(self, action, value=0, event="none"):
        s = self.state
        self.call(
            "PRESENTATION",
            action,
            (s["presentation"] or {}).get("stage", 0),
            s["scene"],
            value,
            43,
            event,
            s["instance"],
        )
        self.refresh()

    def challenge(self, patient):
        if any(
            t["status"] != "done"
            and t["patient_id"] == patient
            and (t["kind"] in ("aid", "site") or t["handoff"])
            for t in self.state["tasks"]
        ):
            return None
        try:
            task = self.call("EPOCH", self.state["instance"], "EMERGENCY", patient)
        except Rejected:
            return None
        if (task["source"] == "dashboard" and task["kind"] == "aid" and task["auto_managed"]
                and task["patient_id"] == patient and not any(t["id"] == task["id"] for t in self.state["tasks"])):
            return task["id"]

    def service_bell(self, task_id):
        # Outside presentation stage 4 BELL is a manual, unlinked site call.
        # Confirm each stage only with the Core's assigned nurse and current lease.
        s = self.state
        task = next((t for t in s["tasks"] if t["id"] == task_id), None)
        if not task or task["status"] == "done" or task["auto_managed"]:
            return
        action = {
            "assigned": "accept",
            "en_route": "arrive",
            "arrived": "complete",
        }.get(task["status"])
        value = 0
        if not action or not task["nurse"]:
            return
        if action == "complete" and not task["patient_id"]:
            p = next(waiting(s), None)
            if not p:
                return
            action, value = "link", p["id"]
        elif action == "complete" and s["clock_ms"] - task["arrived_ms"] < 2000:
            return
        try:
            self.call(
                "TASK",
                task["nurse"],
                task_id,
                task["lease"],
                action,
                value,
                0,
                s["instance"],
            )
        except Rejected as exc:
            if str(exc) not in ("transition", "assignment", "location", "active_aid"):
                raise


def waiting(state):
    return (
        p
        for p in state["patients"]
        if p["simulated"]
        and p["location"] == "A"
        and p["status"] in ("waiting", "triage")
        and not p["emergency_state"]
        and not p["needs_er"]
    )


# Only project fields consumed by the original floor renderer and the game HUD.
# Keep complete route segments, including parked trolley and resume checkpoints.
TASK_FIELDS = """id kind status nurse patient patient_id location trolley destination
    approach approach_ms empty_leg_ms cart_approach cart_origin loaded_path from_return origin
    origin_elapsed origin_trolley reuse_trolley reception redirect handoff return_only
    parking_path parking_ms parking_simulated safe_at fetch_at route_at route_elapsed
    route_simulated arrival_at arrival_simulated return_at return_simulated preempted_task""".split()
STAFF_FIELDS = """id kind status location duty movement stop_position checkpoint_position
    checkpoint return_movement return_trolley""".split()


def fields(record, keys):
    return {k: record[k] for k in keys if k in record}


def board(s):
    """Project only renderer data. Never expose owners, sessions or secrets."""
    data = {
        k: s[k]
        for k in (
            "clock_ms",
            "walk_ms",
            "corridor_bays",
            "trolleys",
            "ambulance_arrivals",
            "resource_load",
        )
    }
    data["simulation"] = fields(s["simulation"], ("clock_ms", "speed", "running"))
    data["presentation"] = fields(s["presentation"], ("stage",))
    data["tasks"] = [fields(t, TASK_FIELDS) for t in s["tasks"] if t["status"] != "done"]
    data["staff"] = [fields(m, STAFF_FIELDS) for m in s["staff"]]
    data["patients"] = [
        {
            k: p[k]
            for k in (
                "id",
                "code",
                "level",
                "initial_level",
                "status",
                "seat",
                "location",
                "posture",
                "movement",
                "stop_position",
                "previous_movements",
                "simulated",
                "needs_er",
                "waiting_for_stretcher",
                "emergency_state",
                "aging_count",
                "wait_seconds",
                "trolley",
            )
            if k in p
        }
        for p in s["patients"]
        if p["status"] != "discharged"
    ]
    data["queue"] = [
        fields(r, ("patient_id", "level", "effective_priority", "wait_seconds", "aging_boost"))
        for r in s["clinic_schedule"]["queues"]["general"]
    ]
    return data
