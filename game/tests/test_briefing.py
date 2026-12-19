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
                        game.advance(game.t + 201)
                        if lesson.mode == "time_skip":
                            self.assertGreater(lesson.snapshot()["seconds"], 0)
                        self.assertTrue(lesson.ready)
                        self.assertFalse(lesson.error, (chapter, index, step["condition"], game.t))
                        self.assertEqual(lesson.index, index)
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
