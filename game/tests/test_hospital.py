import unittest

from game.adapter.hospital import Hospital, board
from game.core.engine import Engine


class CoreIntegration(unittest.TestCase):
    def test_director_and_resource_ownership(self):
        for seed in [31, 43, 77, 103]:
            with self.subTest(seed=seed):
                h = Hospital()
                self.addCleanup(h.close)
                game = Engine("exam", seed, h)
                scene = h.state["scene"]
                seen = set()
                ambulances = []
                for quarter in range(1, 720):
                    game.advance(quarter / 4)
                    s = h.state
                    self.assertEqual(s["simulation"]["clock_ms"], quarter * 250)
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
                    if quarter in (4, 80, 160, 240):
                        self.assertEqual(
                            game.director.phase,
                            {4: "低流量", 80: "尖峰到院", 160: "回穩期", 240: "一般運作"}[quarter],
                        )
                stats = game.director.stats.copy()
                print("Seed", seed, stats, flush=True)
                self.assertEqual(ambulances, [60, 90, 120, 150])
                self.assertEqual(stats["ambulance"], 4)
                self.assertTrue(3 <= stats["bell"] <= 5)
                self.assertTrue(1 <= stats["ward"] <= 2)
                self.assertGreaterEqual(stats["preempt"], 2)
                self.assertGreater(stats["aging"], 0)
                self.assertGreater(stats["resume"], 0)
                game.advance(185)
                self.assertEqual(game.director.stats, stats)
                h.close()
                self.assertIsNotNone(h.process.poll())

    def test_real_assessment_and_original_level(self):
        h = Hospital()
        self.addCleanup(h.close)
        g = Engine("exam", 43, h)
        for t in range(1, 90):
            g.advance(t)
            ready = next((i for i, p in g.targets.items() if p["level"]), None)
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
        self.assertNotIn(ready, g.marks)
