import unittest

from game.adapter.hospital import Hospital
from game.core.engine import Engine
from game.core.scenario import STORY


class Lessons(unittest.TestCase):
    def test_every_cue_waits_for_core(self):
        for chapter, content in enumerate(STORY, 1):
            with self.subTest(chapter=chapter):
                hospital = Hospital()
                try:
                    game = Engine("story", 43, hospital, chapter)
                    lesson = game.brief
                    for index, step in enumerate(content["steps"]):
                        if index:
                            lesson.next()
                        self.assertIn(lesson.mode, {"dialogue", "observe", "fast_forward", "time_skip"})
                        if lesson.mode == "dialogue":
                            self.assertTrue(lesson.ready)
                        if chapter == 3 and index in (2, 3):
                            self.assertFalse(lesson.ready)
                            self.assertEqual(lesson.focus["code"], aging)
                        if chapter == 6 and step["condition"] == "er_departing":
                            self.assertTrue(lesson.skipping)
                        game.advance(game.t + 201)
                        if lesson.mode == "time_skip":
                            self.assertGreater(lesson.snapshot()["seconds"], 0)
                        self.assertTrue(lesson.ready)
                        self.assertFalse(lesson.error, (chapter, index, step["condition"], game.t))
                        self.assertEqual(lesson.index, index)
                        state = hospital.state
                        f = lesson.focus
                        if chapter == 3 and index == 1:
                            aging = f["code"]
                        if chapter == 3 and index in (2, 3, 4):
                            self.assertEqual(f["code"], aging)
                        if chapter == 4 and step["condition"] == "preempt":
                            trolley, nurse = f["trolley"], f["nurse"]
                            self.assertTrue(f["resource"].startswith("CP"))
                        if chapter == 4 and step["condition"] == "resume":
                            self.assertEqual(f["trolley"], trolley)
                            self.assertNotEqual(nurse, f["nurse"])
                            self.assertTrue(any(t["id"] == f["prior"] and t["status"] == "done"
                                                and t["nurse"] == f["nurse"] for t in state["tasks"]))
                        if f.get("task"):
                            task = next(t for t in state["tasks"] if t["id"] == f["task"])
                            if task.get("trolley"):
                                self.assertEqual(task["trolley"], f["trolley"])
                        if chapter == 4 and step["condition"] in ("preempt", "resume"):
                            self.assertEqual(f["task"], lesson.original)
                            self.assertIn(f["stage"], ("suspended",) if step["condition"] == "preempt"
                                          else ("resuming", "returning", "done"))
                        if chapter == 5 and step["condition"] == "patient:surgery":
                            self.assertEqual(f["resource"], "OR01")
                            self.assertTrue(f["doctor"] and f["nurse"])
                        if chapter == 5 and step["condition"] == "aftercare":
                            self.assertIn(f["stage"], ("bed", "recovery"))
                        if chapter == 6 and step["condition"] == "er_reassigned":
                            self.assertTrue(any(r["location"] in ("ER01", "ER02") and
                                                r["patient_id"] == lesson.waiting for r in state["resources"]))
                        if chapter == 7 and step["condition"] == "review":
                            self.assertTrue(any(p["follow_up"] for p in state["patients"]))
                        if step["condition"].startswith("load:"):
                            self.assertEqual(state["resource_load"]["state"], step["condition"].split(":")[1])
                        clock = hospital.state["clock_ms"]
                        game.advance(game.t + 30)
                        self.assertEqual(clock, hospital.state["clock_ms"])
                        self.assertEqual(game.score, 0)
                    print(
                        "Chapter",
                        chapter,
                        "steps",
                        len(content["steps"]),
                        "seconds",
                        game.t,
                        flush=True,
                    )
                finally:
                    hospital.close()
