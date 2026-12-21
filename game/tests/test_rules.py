import unittest
from types import SimpleNamespace

from game.core.engine import B, Engine, rank
from game.core.movement import advance, blink, clamp, distance, legal, route


class Rules(unittest.TestCase):
    def setUp(self):
        self.g = Engine("practice")

    def test_central_spawn_combo_and_awakening(self):
        g = Engine("exam")
        self.assertEqual(g.pos, (50, 49))
        self.assertEqual(legal(g.pos)[0], g.pos)
        for t in (0, 30, 60, 90, 120, 150):
            g.advance(t)
            for skill, cd in (("sweep", 4), ("empower", 6), ("blink", 5), ("zone", 30)):
                self.assertTrue(g.input(skill, [48 if g.pos[0] == 50 else 50, 49]))
                self.assertEqual(g.cd[skill], t + cd)
            self.assertEqual(g.ep, 25)
        self.assertTrue(g.phantom)
        self.assertEqual(g.used["zone"], 6)

    def test_er_eligibility_and_feedback(self):
        from game.core.engine import protection
        p = dict(id=1, ambulance=True, ambulance_triaged=True, emergency_state="")
        for status in ("waiting", "wait_er", "moving_er", "resuscitating", "surgery",
                       "triage", "consulting", "er_reserved", "bed", "er_arrived"):
            self.assertEqual(protection(dict(p, status=status)), "")
            self.assertEqual(protection(dict(p, status=status, emergency_state="pending")), "SOS 評估中")
        g = self.g
        g.targets = {1: g.targets[1]}
        g.input("attack", [12, 49])
        g.targets[1]["protected"] = "急救中"
        g.advance(.2)
        self.assertEqual(g.effects[-1][-1], "急救中")
        self.assertFalse(g.damage)
        g.targets[1]["protected"] = ""
        g.advance(.4)
        g.targets[1]["pos"] = (10, 49)
        g.advance(.61)
        self.assertEqual(g.effects[-1][-1], "前搖中目標移出")
        self.assertEqual(g.selection()[1], "超出距離")
        g.input("aim", [40, 49])
        g.targets[1]["pos"] = (14, 49)
        self.assertEqual(g.selection()[1], "近處目標在扇形外")

    def test_touch_nearest_lock_and_reselection(self):
        g = self.g
        g.input("touch", value=True)
        g.targets = dict(reversed(list(g.targets.items())))
        g.targets[1]["pos"] = (17, 49)
        g.targets[3]["pos"] = (18, 49)
        g.shields[3] = 10
        g.input("aim", [30, 49])
        self.assertEqual(g.snapshot()["preview"], 1)  # Behind, tied with #2.
        self.assertTrue(g.input("empower"))
        self.assertTrue(g.input("attack"))
        self.assertFalse(g.input("attack"))
        g.targets[2]["pos"] = (18, 49)
        self.assertEqual(g.candidate(), 1)
        g.targets[1]["pos"] = (8, 49)
        g.advance(.2)
        self.assertFalse(g.damage)
        self.assertEqual(g.effects[-1][-1], "目標已離開範圍")
        self.assertIn("empower", g.buff)
        g.advance(.4)  # Still held. New swing chooses #2.
        self.assertEqual(g.first_target, 2)
        g.targets[2]["protected"] = "急救中"
        g.targets[1]["pos"] = (17, 49)
        g.advance(.61)
        self.assertFalse(g.damage)
        self.assertEqual(g.effects[-1][-1], "急救中")
        g.advance(.81)
        g.input("attack")
        g.advance(1.02)
        self.assertEqual(g.damage, {1: 70})
        self.assertNotIn("empower", g.buff)

    def test_touch_zone_single_target_and_sweep(self):
        g = self.g
        g.input("touch", value=True)
        g.targets[1]["pos"] = (12, 49)
        g.targets[2]["pos"] = (18, 59)
        self.assertIsNone(g.candidate())
        self.assertTrue(g.input("zone"))
        self.assertEqual(g.candidate(), 1)
        g.input("attack")
        g.advance(.16)
        self.assertEqual(g.damage, {1: 70})
        g.input("sweep")
        self.assertEqual(g.damage, {2: 42})  # #1 crossed the reset threshold.
        self.assertEqual(g.hits, 1)

    def test_mobile_blink_confirmation_quick_cast_and_movement(self):
        g = self.g
        g.input("touch", value=True)
        self.assertFalse(g.input("quickBlink"))
        g.pos = (40, 25)
        g.input("landing", [41, 25])
        self.assertFalse(g.snapshot()["canBlink"])
        for point in ([41, 25], [40, 25], [65, 25]):
            self.assertFalse(g.input("confirmBlink", point))
        self.assertEqual((g.ep, g.cd["blink"]), (100, 0))
        g.input("landing", [46, 25])
        snap = g.snapshot()
        self.assertTrue(snap["canBlink"])
        self.assertTrue(g.input("confirmBlink", snap["landing"]))
        self.assertEqual(g.pos, snap["landing"])
        self.assertGreater(g.pos[0], 41)
        self.assertFalse(g.snapshot()["canBlink"])
        self.assertTrue(g.input("stick", [0, 1]))
        g.advance(.1)
        self.assertGreater(g.pos[1], 25)
        self.assertTrue(g.input("attack"))
        g.input("stick", [0, 0])
        g.advance(5)
        y = g.pos[1]
        self.assertTrue(g.input("quickBlink"))
        self.assertGreater(g.pos[1], y)
        g.advance(10)
        g.input("stick", [-1, 0])
        x = g.pos[0]
        self.assertTrue(g.input("quickBlink"))
        self.assertLess(g.pos[0], x)
        g.input("touch", value=False)
        self.assertFalse(g.input("quickBlink"))

    def test_routes_and_blink(self):
        start, other = (32, 25), (50, 25)
        self.assertEqual(route(start, other), [(32, 42), (32, 49), (50, 49), (50, 42), other])
        self.assertEqual(route(start, other, True), [other])
        self.assertEqual(blink(start, other, 60), other)
        for point in [(41, 25), (23, 15), (99, 100), (50, 25)]:
            end = blink(start, point, 26)
            self.assertEqual(legal(end)[0], end)
            self.assertLessEqual(distance(start, end), 26.00001)
        self.assertEqual(blink(start, (41, 25), 26), (40, 25))
        self.assertEqual(blink(start, other, 60, True), other)
        self.assertLessEqual(distance(start, blink(start, (500, 25), 26, True)), 26.00001)
        self.assertEqual(blink(start, (-1, -1), 99, True), (3, 6))
        path = route((88, 89), (30, 90))
        self.assertIn((78.5, 89), path)
        self.assertIn((78.5, 49), path)
        pos = (88, 89)
        while path:
            pos = advance(pos, path, 1)
            self.assertEqual(legal(pos)[0], pos)
        self.assertEqual(clamp((500, 400)), (97, 96))

    def test_touch_walls_release_and_blink_preview(self):
        g = self.g
        self.assertFalse(g.input("stick", [3, 0]))
        g.pos = (18, 43)
        g.input("stick", [0, -1])
        g.advance(1)
        self.assertEqual(g.pos, (18, 42))
        g.pos = (12, 43)
        g.input("stick", [0, -1])
        g.advance(1.3)
        self.assertLess(g.pos[1], 42)
        g.input("stick", [0, 0])
        before = g.pos
        g.advance(2)
        self.assertEqual(g.pos, before)
        g.input("landing", [79, 38])
        end = g.snapshot()["landing"]
        self.assertTrue(g.input("blink", [79, 38]))
        self.assertEqual(end, g.pos)
        g.advance(5)
        g.input("stick", [1, 0])
        g.advance(6)
        self.assertLessEqual(distance(end, g.pos), 3.04)
        g.tool("phantom", True)
        g.pos = (96, 20)
        g.input("stick", [1, 0])
        g.advance(7)
        self.assertEqual(g.pos, (97, 20))

    def test_attack_timeline_hold_and_release(self):
        g = self.g
        g.input("attack", [12, 49])
        self.assertFalse(g.input("attack", [12, 49]))
        g.input("move", [35, 49])
        g.advance(0.19)
        g.input("hold", [40, 49])
        self.assertEqual(g.snapshot()["locked"][1], (12, 49))
        self.assertEqual(g.damage, {})
        self.assertEqual(g.pos, (18, 49))
        g.advance(0.21)
        self.assertEqual(g.damage, {1: 35})
        g.advance(0.45)
        g.path.clear()
        self.assertEqual(g.pos, (18, 49))
        for t in [2, 2.5, 2.9, 3.1]:
            g.advance(t)
            g.input("hold", [13, 49])
        self.assertEqual(g.used["attack"], 1)  # lost input lease cannot resume by itself
        g.input("attack", [13, 49])
        for tick in range(32, 65):
            g.advance(tick / 10)
            g.input("hold", [13, 49])
        self.assertEqual(g.used["attack"], 6)
        g.input("release")
        g.advance(10)
        self.assertEqual(g.used["attack"], 6)

    def test_preview_priority_and_moving_target(self):
        g = self.g
        self.assertTrue(g.input("aim", [12, 49]))
        g.targets[2]["pos"] = (17, 50)
        g.targets[3]["pos"] = (14, 49)
        self.assertEqual(g.snapshot()["preview"], 3)
        g.shields[3] = 1
        self.assertEqual(g.snapshot()["preview"], 1)  # farther, but exactly on axis
        g.targets[1]["protected"] = "bed"
        self.assertEqual(g.snapshot()["preview"], 2)
        g.input("attack", [12, 49])
        g.input("aim", [36, 49])
        self.assertEqual(g.snapshot()["preview"], 2)
        g.targets[2]["pos"] = (20, 49)
        self.assertIsNone(g.snapshot()["preview"])
        g.advance(0.21)
        self.assertEqual(g.damage, {})
        self.assertEqual(g.snapshot()["preview"], 2)

    def test_ranges_and_single_empowered_strike(self):
        g = self.g
        self.assertEqual(g.reach(), 8.5)
        g.input("aim", [18, 70])
        for i, d in enumerate((10.625, 12.75, 12.751), 1):
            g.targets[i]["pos"] = (18, 49 + d)
        g.input("empower")
        self.assertIsNone(g.candidate())
        g.input("sweep")
        self.assertEqual(g.damage, {1: 42, 2: 42})
        g.input("zone")
        self.assertEqual(g.reach(), 10.625)
        self.assertEqual(g.candidate(), 1)
        g.targets[2]["pos"] = (19, 55)
        g.input("attack", [18, 70])
        g.advance(0.15)
        self.assertEqual(g.damage.get(2), 42)
        self.assertEqual(g.hits, 1)
        self.assertNotIn("empower", g.buff)

    def test_buffs_cost_expiry_and_limit(self):
        g = self.g
        g.tool("level", 5)
        for action in ["zone", "empower", "sweep"]:
            self.assertTrue(g.input(action))
            self.assertFalse(g.input(action))
        self.assertEqual(g.ep, 35)
        self.assertIn("empower", g.buff)
        g.input("attack", [12, 49])
        g.input("release")
        g.advance(0.14)
        self.assertEqual(g.damage[1], 24)
        self.assertEqual(g.damage[2], 24)
        g.advance(0.15)
        self.assertEqual(g.damage[1], 84)
        self.assertEqual((g.total_damage, g.skill_damage), (108,108))
        self.assertNotIn("empower", g.buff)
        self.assertEqual((g.lock, g.cd["attack"]), (0.35, 0.4))
        g.advance(8)
        self.assertFalse(g.buff)
        self.assertAlmostEqual(g.ep, 55)
        for t in (30, 60, 90):
            g.advance(t)
            self.assertTrue(g.input("zone"))
        g.advance(119.99)
        self.assertFalse(g.input("zone"))
        self.assertEqual(g.ep, 100)
        g.advance(120)
        self.assertTrue(g.input("zone"))
        self.assertEqual(g.used["zone"], 5)
        self.assertEqual(g.ep, 60)
        g.ep = 9
        self.assertFalse(g.input("blink", [23, 49]))
        self.assertEqual(g.cd["blink"], 0)
        g.gift(2)
        self.assertTrue(g.input("blink", [23, 49]))
        self.assertEqual(g.ep, 4)
        g.advance(131)
        self.assertFalse(g.buff)

    def test_invalid_landing_and_attack_during_blink(self):
        g = self.g
        for target in (None, [0], [float("nan"), 0], g.pos):
            self.assertFalse(g.input("blink", target))
        self.assertEqual((g.ep, g.used["blink"]), (100, 0))
        g.input("attack", [12, 49])
        g.input("blink", [94, 49])
        g.advance(0.6)
        self.assertEqual(g.damage[1], 35)
        self.assertAlmostEqual(distance((18, 49), g.pos), 18.2)
        g.advance(1.51)
        self.assertIn("blink", g.buff)
        g.advance(3)
        self.assertNotIn("blink", g.buff)

    def test_blink_and_miss(self):
        g = self.g
        g.input("move", [12, 49])
        self.assertTrue(g.input("blink", [18, 31]))
        self.assertEqual(g.pos, (18, 31))
        self.assertFalse(g.path)
        g.input("move", [18, 37])
        g.advance(0.05)
        self.assertGreater(g.pos[1], 31)
        self.assertTrue(g.input("attack", [18, 49]))
        g.input("release")
        for p in g.targets.values():
            p["pos"] = (95, 80)
        g.advance(0.36)
        self.assertFalse(g.damage)
        self.assertEqual(g.cd["attack"], 0.45)
        self.assertTrue(any(e[2] == "miss" for e in g.effects))

    def test_each_swing_samples_once(self):
        g = self.g
        g.input("attack", [12, 49])
        for tick in range(1, 19):
            g.advance(tick / 10)
            g.input("hold", [26, 49])
        self.assertEqual(g.damage, {1: 35, 2: 67})
        self.assertEqual(g.hits, 3)
        g.advance(4)
        g.input("attack", [26, 49])
        g.advance(4.4)
        self.assertEqual(g.hits, 4)
        self.assertEqual(g.damage[2], 95)

    def test_triage_damage_aging_and_scoring_once(self):
        for level, (base, bonus) in enumerate(B["levels"]):
            g = Engine("exam")
            g.director = SimpleNamespace(h=SimpleNamespace(challenge=lambda i: 123))
            p = {
                "id": 1,
                "code": "S01",
                "location": "A",
                "seat": 1,
                "simulated": True,
                "auto_managed": True,
                "needs_er": False,
                "level": 3,
                "initial_level": 0,
                "status": "triage",
                "ambulance": False,
                "emergency_state": "",
            }
            state = {"tasks": [], "patients": [p]}
            g.sync(state)
            self.assertTrue(g.hit(1, 25))
            self.assertTrue(g.hit(1, 25))
            self.assertEqual(g.damage[1], 50)
            self.assertFalse(g.score)
            p.update(initial_level=level, status="waiting", aging_count=2)
            g.sync(state)
            g.sync(state)
            self.assertEqual(g.damage[1], 50)
            g.hit(1, 25)
            self.assertEqual(g.damage[1], min(100, 50 + [25, 90, 50, 35, 25, 20][level]))
            if not g.active:
                g.hit(1, 100)
            self.assertEqual(g.score, base)
            self.assertEqual(g.active[1], (123, 15))
            state["tasks"] = [{"id": 123, "status": "done", "handoff": False}]
            g.sync(state)
            self.assertFalse(g.hit(1, 150))
            self.assertNotIn(1, g.damage)
            self.assertEqual(g.outcomes[-1][2], "assessed")
            g.t = 24.99
            self.assertFalse(g.hit(1, 150))
            g.t = 25
            self.assertTrue(g.hit(1, 150))
            self.assertEqual(g.score, base)
            state["tasks"][0]["status"] = "assigned"
            g.t = 40
            g.sync(state)
            self.assertEqual(g.score, base + bonus)
            g.t = 41
            self.assertFalse(g.hit(1, 150))
            g.t = 56
            g.sync(state)
            self.assertEqual(g.score, base + bonus)
            g.t = 70
            g.hit(1, 25)
            p["status"] = "discharged"
            g.sync(state)
            self.assertFalse(g.targets or g.damage or g.shields)

    def test_decay_switch_miss_and_skill_exemptions(self):
        for touch in (False, True):
            g = Engine("practice")
            g.input("touch", value=touch)
            g.tool("level", 5)
            def swing(target=2):
                g.pos = g.targets[target]["pos"]
                self.assertTrue(g.input("attack", g.pos))
                g.input("release")
                g.advance(g.t + 1)
            for expected in (20, 18, 16, 14, 12, 10, 10):
                before = g.total_damage
                swing()
                self.assertEqual(g.total_damage - before, expected)
            g.pos = (70, 49)
            g.input("attack", [70, 49])
            g.input("release")
            g.advance(g.t + 8)
            self.assertEqual(g.decay(2), .5)
            swing(1)
            self.assertEqual(g.decay(2), 1)
            swing()
            self.assertEqual(g.streak, 1)
            g.input("sweep")
            g.input("empower")
            swing()
            self.assertEqual(g.skill_damage, 24*2 + 40)
            self.assertEqual(g.streak, 1)
            g.input("zone")
            swing(1)
            self.assertEqual(g.streak_id, 2)
            self.assertEqual(g.decay(2), .9)
            self.assertEqual(g.skill_damage, 24*2 + 40 + 40)

    def test_combo_counts_actual_hp_and_freezes(self):
        g = self.g
        g.tool("level", 4)
        g.tool("count", 1)
        g.input("attack", [13, 49])
        g.advance(.3)
        g.input("sweep")
        g.input("empower")
        g.advance(.81)
        g.input("attack", [13, 49])
        g.advance(1.1)
        self.assertEqual((g.streak, g.total_damage, g.skill_damage, g.hits), (1, 100, 75, 2))
        self.assertEqual(g.struck, {1})
        self.assertNotIn(1, g.damage)

    def test_deferred_challenge_and_rescue_clock(self):
        g = Engine("exam")
        replies = iter((None, None, 31, None))
        g.director = SimpleNamespace(h=SimpleNamespace(challenge=lambda i: next(replies)))
        p = dict(id=1, code="S01", location="A", seat=1, simulated=True, auto_managed=True,
                 initial_level=4, status="surgery", emergency_state="")
        state = dict(patients=[p], tasks=[])
        g.sync(state)
        g.hit(1, 100)
        self.assertFalse(g.hit(1, 100))
        self.assertEqual(g.score, 0)
        for g.t in (.25, 1, 1.5, 2):
            g.sync(state)
        self.assertEqual(g.active, {1:(31, 17)})
        self.assertEqual(g.score, 25)
        state["tasks"] = [dict(id=31, status="done", finished_ms=3250)]
        g.t = 3.5
        g.sync(state)
        self.assertEqual(g.shields[1], 28.25)
        g.paused = True
        g.advance(90)
        self.assertEqual(g.t, 3.5)
        g.paused = False
        g.pos = g.targets[1]["pos"]
        g.input("sweep")
        self.assertFalse(g.damage)
        g.t = 28.25
        g.hit(1, 100)
        g.t += 15
        g.sync(state)
        self.assertFalse(g.deferred or g.active or g.damage)
        self.assertEqual(g.score, 25)

    def test_blink_integrates_burst_fatigue_and_awakening(self):
        for t, speed in ((0, .7), (150, 1)):
            g = Engine("exam")
            g.advance(t)
            g.input("blink", [46, 49])
            g.input("move", [90, 49])
            for elapsed, factor in ((1, 1.5), (1.5, 2.0625), (3, 3.375), (4, 4.375)):
                g.paused = True
                frozen = g.pos, g.t, dict(g.buff)
                g.advance(t+5)
                self.assertEqual(frozen, (g.pos, g.t, g.buff))
                g.paused = False
                g.advance(t+elapsed)
                self.assertAlmostEqual(distance((46,49),g.pos), factor*speed*62/5)
            self.assertAlmostEqual(g.walked, distance((46,49),g.pos))
            self.assertAlmostEqual(g.blinked, 6.4)

    def test_rescue_shield_crosses_awakening_and_blocks_all_damage(self):
        g = Engine("exam")
        g.advance(149)
        g.targets = {1: dict(code="T1", level=4, protected="", pos=(50,49))}
        g.points[1] = dict(code="T1", level=4, base=25, bonus=0)
        g.active[1] = (12, 155)
        g.resolve(1, "assessed")
        g.input("touch", value=True)
        g.input("empower")
        g.input("zone")
        g.advance(150)
        self.assertTrue(g.phantom)
        self.assertEqual(g.shields[1], 174)
        g.paused = True
        g.advance(176)
        self.assertEqual(g.t, 150)
        g.paused = False
        g.input("attack")
        g.input("release")
        g.input("sweep")
        g.advance(150.5)
        self.assertFalse(g.damage)
        self.assertIn("empower", g.buff)
        g.advance(173.99)
        self.assertIsNone(g.candidate())
        g.advance(174)
        self.assertEqual(g.candidate(), 1)
        g.input("attack")
        g.advance(180)
        stats = g.snapshot()["performance"]
        self.assertEqual(stats["unique"], 1)
        self.assertEqual(stats["damage"], 25)
        self.assertFalse(g.hit(1, 100))
        self.assertEqual(stats, g.snapshot()["performance"])

    def test_final_phase_and_freeze(self):
        g = Engine("exam")
        g.advance(149.9)
        self.assertFalse(g.phantom)
        g.input("zone")
        g.advance(150.15)
        self.assertTrue(g.phantom)
        self.assertIn("zone", g.buff)
        self.assertEqual(g.used["zone"], 1)
        g.advance(179.8)
        g.points[9] = {"code": "S09", "level": 4, "base": 50, "bonus": 0}
        g.score = 50
        g.active[9] = (456, 180.0)
        g.input("attack", [13, 49])
        g.advance(181)
        self.assertEqual(g.t, 180)
        self.assertEqual(sum(k == "awaken" for _, _, k, _ in g.logs), 1)
        self.assertTrue(g.ended)
        self.assertFalse(g.phantom or g.swing or g.buff or g.damage)
        self.assertFalse(g.input("attack", [20, 30]))
        self.assertFalse(g.input("zone"))
        g.advance(300)
        g.award(9, "bonus")
        self.assertEqual(g.score, 50)
        self.assertEqual(g.outcomes, [[9, 456, "unfinished", 180]])
        self.assertEqual(
            [rank(n)[0] for n in (0, 49, 50, 149, 150, 300, 500, 799, 800)],
            ["D", "D", "C", "C", "B", "A", "S", "S", "SS"],
        )

    def test_tutorial_blink_routes_share_lesson_limits(self):
        g = Engine("tutorial")
        g.input("touch", value=True)
        g.input("stick", [0, -1])
        g.input("stick", [0, 0])
        g.input("landing", [18, 31])
        self.assertFalse(g.snapshot()["canBlink"])
        self.assertFalse(g.input("confirmBlink", [18, 31]))
        self.assertFalse(g.input("quickBlink"))
        self.assertFalse(g.input("blink", [18, 31]))
        self.assertEqual((g.ep, g.used["blink"], g.pos), (100, 0, (18, 49)))
        g.input("skip")
        g.input("landing", [18, 31])
        self.assertTrue(g.snapshot()["canBlink"])
        self.assertTrue(g.input("confirmBlink", [18, 31]))

    def test_tutorial_and_isolation(self):
        g = Engine("tutorial")
        def advance_lesson():
            index = g.step
            self.assertTrue(g.lesson_ready, g.exercise)
            self.assertTrue(g.input("lessonNext", value=index))
            self.assertFalse(g.input("lessonNext", value=index))

        def attack(x=19):
            self.assertTrue(g.input("attack", [x, 49]))
            g.input("release")
            g.advance(g.t + .81)

        self.assertFalse(g.input("lessonNext", value=0))
        g.input("move", [16, 49])
        g.advance(.5)
        advance_lesson()
        self.assertTrue(g.input("lessonPrev", value=1))
        self.assertEqual(g.step, 0)
        g.input("move", [16, 49])
        g.advance(1)
        advance_lesson()
        attack()
        advance_lesson()
        for _ in range(3):
            attack()
        advance_lesson()
        attack()
        self.assertFalse(g.lesson_ready)
        attack()
        self.assertEqual(g.damage[2], 47)
        advance_lesson()
        attack(13)
        self.assertEqual(g.damage[1], 25)
        advance_lesson()
        self.assertTrue(g.input("sweep"))
        self.assertEqual(g.damage, {1:30, 2:30})
        self.assertEqual(g.ep, 85)
        self.assertFalse(g.input("sweep"))
        advance_lesson()
        g.input("empower")
        attack()
        self.assertEqual(g.damage[2], 50)
        advance_lesson()
        self.assertTrue(g.input("blink", [18, 31]))
        g.advance(g.t+2)
        self.assertFalse(g.lesson_ready)
        g.advance(g.t+1.01)
        advance_lesson()
        self.assertTrue(g.input("zone"))
        attack()
        advance_lesson()
        attack()
        g.input("sweep")
        g.input("empower")
        attack()
        self.assertEqual(g.streak, 1)
        advance_lesson()
        g.input("zone")
        g.input("empower")
        attack()
        attack()
        self.assertIn(2, g.active)
        self.assertFalse(g.hit(2, 25))
        g.advance(g.demo_until)
        self.assertEqual(g.shields[2], g.t + 25)
        self.assertFalse(g.hit(2, 25))
        self.assertIsNone(g.director)
        advance_lesson()
        advance_lesson()
        self.assertTrue(g.phantom)
        g.input("move", [18, 31])
        g.advance(g.t+2)
        advance_lesson()
        self.assertEqual(g.mode, "practice")
        g.tool("infinite", True)
        fresh = Engine("exam")
        self.assertFalse(fresh.tools["infinite"])
        self.assertFalse(fresh.input("tool", "phantom", True))
        self.assertFalse(fresh.phantom)
        g = Engine("tutorial")
        g.input("skip")
        self.assertEqual(g.mode, "practice")
