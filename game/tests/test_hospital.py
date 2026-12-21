import json
import subprocess
import sys
import unittest
from urllib.request import urlopen

from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from game.adapter.hospital import ROOT, Hospital, board
from game.core.engine import Engine


class CoreIntegration(unittest.TestCase):
    def test_pause_during_windup(self):
        from game.app import Session

        session = Session()
        self.addCleanup(session.close)
        session.start("exam", power="invalid")
        self.assertIsNone(session.game)
        session.start("exam")
        game = session.game
        game.input("empower")
        game.input("attack", [11, 25])
        game.input("move", [28, 49])
        session.handle({"id": session.id, "action": "pause", "value": True})
        self.assertTrue(game.paused)
        state = game.snapshot()
        clock = session.hospital.state["simulation"]["clock_ms"]
        session.last -= 45
        session.tick()
        self.assertEqual(session.hospital.call("STATE")["simulation"]["clock_ms"], clock)
        self.assertEqual(state, game.snapshot())
        self.assertFalse(game.held or game.path)
        self.assertFalse(game.input("zone"))
        session.handle({"id": session.id, "action": "pause", "value": False})
        session.last -= 1
        session.tick()
        self.assertTrue(1 <= game.t < 2)
        self.assertGreater(session.hospital.state["simulation"]["clock_ms"], clock)
        self.assertEqual(game.used["attack"], 1)
        self.assertFalse(game.swing)

    def test_single_player_reconnect(self):
        server = subprocess.Popen(
            [sys.executable, "-m", "game.app"],
            cwd=ROOT.parent,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            addr = server.stdout.readline().split("http://")[1].split()[0]

            with urlopen("http://" + addr) as page:
                cookie = page.headers["Set-Cookie"].split(";")[0]

            def player():
                return connect("ws://" + addr + "/play", origin="http://" + addr,
                               additional_headers={"Cookie": cookie}, proxy=None)

            with player() as ws:
                ws.send(json.dumps({"action": "start", "mode": "exam", "seed": 43}))
                for _ in range(10):
                    msg = json.loads(ws.recv(timeout=5))
                    if msg.get("mode") == "exam":
                        break
                self.assertEqual(msg.get("mode"), "exam")
                with self.assertRaises(InvalidStatus) as denied, player():
                    self.fail("Two simultaneous clients admitted")
                self.assertEqual(denied.exception.response.status_code, 403)

            # Reconnect immediately, before the previous sender's next frame.
            previous = msg["t"]
            for _ in range(6):
                with player() as ws:
                    self.assertIn("balance", json.loads(ws.recv(timeout=5)))
                    state = json.loads(ws.recv(timeout=5))
                    self.assertEqual(state["id"], msg["id"])
                    self.assertGreater(state["t"], previous)
                    previous = state["t"]
        finally:
            server.terminate()
            server.wait(8)
            server.stdout.close()

    def test_director_and_resource_ownership(self):
        for seed, power in [
            (31, "disturb"),
            (43, "disturb"),
            (77, "disturb"),
            (103, "disturb"),
            (43, "summon"),
            (43, "curse"),
        ]:
            with self.subTest(seed=seed, power=power):
                h = Hospital()
                self.addCleanup(h.close)
                game = Engine("exam", seed, h, power=power)
                start = h.state["simulation"]["clock_ms"]
                self.assertEqual(start, 80000)
                self.assertEqual(h.state["capacity"]["nurses"], 9)
                self.assertEqual(h.state["simulation"]["spawned"] - game.director.warm_departures, 15)
                self.assertEqual(len(game.targets), 15)
                self.assertTrue(all(not game.protection(i) for i in game.targets))
                statuses = {p["status"] for p in h.state["patients"]}
                self.assertIn("bed", statuses)
                self.assertIn("er_arrived", statuses)
                self.assertEqual((game.t, game.score, game.triggers), (0,0,0))
                scene = h.state["scene"]
                seen = set()
                ambulances = []
                sirens = set()
                for quarter in range(1, 720):
                    game.advance(quarter / 4)
                    self.assertEqual(game.triggers, quarter // {"summon":120,"disturb":160,"curse":60}[power])
                    sirens.update(seq for seq, _, kind, _ in game.logs if kind == "ambulance")
                    self.assertEqual(game.ep, 100)
                    if power == "curse":
                        rounds = [t["patient_id"] for t in h.state["tasks"]
                                  if t["kind"] == "round" and t["status"] != "done"]
                        self.assertEqual(len(rounds), len(set(rounds)))
                    s = h.state
                    self.assertEqual(s["simulation"]["clock_ms"], start + quarter * 250)
                    self.assertEqual(s["scene"], scene)
                    self.assertEqual(s["simulation"]["speed"], 1)
                    if quarter % 4 == 0:
                        view = board(s)
                        for key in ["nurse", "trolley"]:
                            owners = [t[key] for t in view["tasks"] if t.get(key)]
                            self.assertEqual(len(owners), len(set(owners)))
                        for row in view["queue"]:
                            self.assertGreaterEqual(row["effective_priority"], min(3, row["level"]))
                        for p in s["patients"]:
                            if p["ambulance"] and p["id"] not in seen:
                                seen.add(p["id"])
                                ambulances.append(quarter // 4)
                    if quarter in (4, 120, 240, 600):
                        self.assertEqual(
                            game.director.phase,
                            {
                                4: "開局高流量",
                                120: "回穩期",
                                240: "一般運作",
                                600: "幻影覺醒",
                            }[quarter],
                        )
                stats = game.director.stats.copy()
                print("Seed", seed, power, game.successes, stats, flush=True)
                expected = [60, 90, 120, 150]
                if power == "summon":
                    expected += list(range(30, 180, 30))
                    self.assertEqual(len(game.director.metrics.summoned), 5)
                    self.assertEqual(game.successes, 5)
                elif power == "curse":
                    self.assertEqual(game.successes, len(game.director.rounds))
                    self.assertTrue(0 < game.successes <= 33)
                    self.assertFalse(game.director.metrics.sos)
                else:
                    self.assertEqual(game.successes, len(game.director.metrics.sos))
                    self.assertTrue(0 < game.successes <= 12)
                self.assertEqual(ambulances, sorted(expected))
                self.assertEqual(len(sirens), len(expected))
                self.assertEqual(stats["ambulance"], len(expected))
                self.assertEqual(stats["arrivals"], 40 + len(game.director.metrics.summoned))
                self.assertEqual(game.triggers, {"summon":5,"disturb":4,"curse":11}[power])
                self.assertEqual(game.score, 0)
                self.assertTrue(3 <= stats["bell"] <= 5)
                self.assertTrue(1 <= stats["ward"] <= 2)
                self.assertGreaterEqual(stats["preempt"], 2)
                self.assertGreater(stats["aging"], 0)
                self.assertGreater(stats["resume"], 0)
                game.advance(185)
                final = game.director.stats.copy()
                self.assertEqual({k: final[k] for k in stats}, stats)
                self.assertEqual(sum(final["duration"].values()), 180)
                self.assertEqual(len(final["timeline"]), 180)
                self.assertGreater(final["duration"]["YELLOW"], 0)
                self.assertGreater(final["duration"]["RED"], 0)
                self.assertTrue(all(0 <= v <= 100 for v in final["utilization"].values()))
                game.advance(400)
                self.assertEqual(game.director.stats, final)
                h.close()
                self.assertIsNotNone(h.process.poll())

    def test_post_round_control_uses_same_plan_and_no_power(self):
        from game.app import Session

        s = Session()
        self.addCleanup(s.close)
        s.client = object()
        s.start("exam", seed=43, power="summon")
        plan = list(s.game.director.plan)
        initial = s.hospital.state["patients"]
        resources = s.hospital.state["resources"]
        self.assertEqual(s.game.director.metrics.discharged, set())
        def attributes(rows):
            return [(p["id"], p["initial_level"], p["level"], p["status"], p["location"],
                     p["needs_bed"], p["ambulance"]) for p in rows]
        s.last -= 181
        s.tick()
        self.assertTrue(s.game.ended)
        self.assertEqual(s.hospital.state["simulation"]["clock_ms"], 260000)
        self.assertIsNotNone(s.hospital.process.poll())
        self.assertIsNone(s.replay)
        self.assertTrue(s.has_slot)
        frozen = json.dumps(s.game.snapshot())
        s.replay_batch = 0  # Compare both runs at exactly t=0.
        s.tick()
        s.replay_batch = 2
        control = s.replay
        self.assertIsNone(control.power)
        self.assertEqual(control.director.plan, plan)
        self.assertEqual(len(control.director.h.state["patients"]), len(initial))
        self.assertEqual(attributes(control.director.h.state["patients"]), attributes(initial))
        self.assertEqual(resources, control.director.h.state["resources"])
        for _ in range(90):
            s.tick()
        self.assertIsNone(s.replay)
        self.assertFalse(s.has_slot)
        self.assertIsNotNone(control.director.h.process.poll())
        self.assertEqual(control.director.h.state["simulation"]["clock_ms"], 260000)
        self.assertEqual(control.used["attack"], 0)
        self.assertEqual(control.triggers, 0)
        self.assertEqual(s.comparison["ambulance"], 4)
        self.assertEqual(s.comparison["arrivals"], 40)
        self.assertEqual(sum(s.comparison["duration"].values()), 180)
        self.assertLessEqual(s.comparison["meanLoad"], s.comparison["peak"])
        self.assertEqual(frozen, json.dumps(s.game.snapshot()))
        s.start("practice")
        self.assertIsNone(s.comparison)

    def test_assessment_during_clinical_care_and_transfer(self):
        for status, at in (("resuscitating", 1.75), ("surgery", 4.75), ("moving_er", 33.5)):
            with self.subTest(status=status):
                h = Hospital()
                try:
                    g = Engine("exam", 43, h, power=None)
                    g.advance(at)
                    i = next(p["id"] for p in h.state["patients"] if p["status"] == status)
                    self.assertTrue(g.hit(i, 150))
                    self.assertFalse(g.hit(i, 150))
                    task_id, deadline = g.active[i]
                    tasks = [task for task in h.call("STATE")["tasks"]
                             if task["patient_id"] == i and task["kind"] == "aid" and task["status"] != "done"]
                    self.assertEqual([task["id"] for task in tasks], [task_id])
                    if status == "moving_er":
                        self.assertEqual(tasks[0]["status"], "queued")
                    self.assertEqual(deadline, at + 15)
                    g.advance(at + 17)
                    self.assertEqual(len(g.outcomes), 1)
                    self.assertIn(g.outcomes[0][2], ("assessed", "bonus"))
                    self.assertFalse(g.hit(i, 150))
                    self.assertNotIn(i, g.damage)
                finally:
                    h.close()

    def test_harvest_keeps_care_until_real_discharge(self):
        for initial, at, procedure, ward in (
            ("surgery", 4.75, "surgery", "recovery"),
            ("moving_er", 33.5, "resuscitating", "bed"),
        ):
            with self.subTest(initial=initial):
                h = Hospital()
                self.addCleanup(h.close)
                g = Engine("exam", 43, h, power=None)
                g.advance(at)
                patient = next(p for p in h.state["patients"] if p["status"] == initial)
                i = patient["id"]
                self.assertTrue(g.hit(i, 150))
                aid, deadline = g.active[i]
                g.advance(deadline)
                self.assertEqual(g.outcomes, [[i, aid, "bonus", deadline]])
                self.assertTrue(any(t["id"] == aid and t["status"] != "done" for t in h.state["tasks"]))
                score = g.score
                stages = []
                doctor = transfer = None
                returned = False
                while g.t < 179.75:
                    state = h.state
                    active = [t for t in state["tasks"] if t["patient_id"] == i and t["status"] != "done"]
                    rooms = [r for r in state["resources"] if r.get("patient_id") == i]
                    beds = [r for r in state["beds"] if r["patient_id"] == i]
                    carts = [r for r in state["trolleys"] if r["patient_id"] == i]
                    visible = next((p for p in board(state)["patients"] if p["id"] == i), None)
                    if not visible:
                        self.assertIn(i, g.director.metrics.discharged)
                        self.assertNotIn(i, g.targets)
                        self.assertFalse(active or rooms or beds or carts)
                        break
                    self.assertEqual(g.protection(i), "已收割")
                    self.assertTrue(g.targets[i]["harvested"])
                    self.assertFalse(g.hit(i, 150))
                    status = visible["status"]
                    if not stages or status != stages[-1]:
                        stages.append(status)
                    if status == procedure:
                        room, = rooms
                        doctor = room["doctor"]
                        self.assertTrue(doctor and room["nurse"])
                        self.assertTrue(any(t["nurse"] == room["nurse"] and t["kind"] == "support" for t in active))
                    if status == "moving_bed" and transfer is None:
                        self.assertFalse(rooms)
                        self.assertTrue(any(m["id"] == doctor and m["duty"] == "idle" for m in state["staff"]))
                        self.assertTrue(beds)
                        cart, = carts
                        self.assertEqual(cart["status"], "transporting")
                        transfer = cart["task_id"]
                        self.assertTrue(any(t["id"] == transfer and t["nurse"] for t in active))
                    if status == ward:
                        self.assertEqual(beds[0]["location"], visible["location"])
                        self.assertFalse(rooms)
                        if not carts and not any(t["id"] == transfer for t in active):
                            returned = True
                    g.advance(g.t + .25)
                else:
                    self.fail("Harvested patient never discharged")
                self.assertIsNotNone(transfer)
                self.assertTrue(returned)
                self.assertLess(stages.index(procedure), stages.index("moving_bed"))
                self.assertLess(stages.index("moving_bed"), stages.index(ward))
                self.assertEqual(g.score, score)
                self.assertEqual(len(g.outcomes), 1)
                h.close()

    def test_real_assessment_and_original_level(self):
        h = Hospital()
        self.addCleanup(h.close)
        g = Engine("exam", 43, h)
        peer_core = Hospital()
        self.addCleanup(peer_core.close)
        peer = Engine("exam", 77, peer_core, power="summon")
        peer.paused = True
        untouched = json.dumps(peer.snapshot())
        for t in range(1, 90):
            g.advance(t)
            ready = next(
                (i for i, p in g.targets.items() if p["level"] and not p["protected"]),
                None,
            )
            if ready:
                break
        self.assertIsNotNone(ready)
        target = g.targets[ready]
        g.pos = target["pos"]
        g.input("empower")
        g.input("zone")
        g.input("attack", g.pos)
        g.advance(t + 0.21)
        for tick in range(3):
            if ready in g.active:
                break
            g.advance(g.t + 1.1)
            if ready in g.targets:
                g.pos = g.targets[ready]["pos"]
                g.input("attack", g.pos)
                g.advance(g.t + 0.21)
        self.assertIn(ready, g.active)
        self.assertEqual(g.points[ready]["level"], target["level"])
        task = next(t for t in h.call("STATE")["tasks"] if t["id"] == g.active[ready][0])
        self.assertEqual(
            (task["source"], task["kind"], task["patient_id"], task["auto_managed"]),
            ("dashboard", "aid", ready, True),
        )
        g.advance(g.t + 16)
        self.assertTrue(g.outcomes)
        self.assertNotIn(ready, g.damage)
        self.assertGreater(g.score, 0)
        self.assertEqual(untouched, json.dumps(peer.snapshot()))
        self.assertEqual(peer_core.call("STATE")["simulation"]["clock_ms"], 80000)
        h.close()
        peer.paused = False
        peer.advance(1)
        self.assertEqual(peer_core.state["simulation"]["clock_ms"], 81000)
