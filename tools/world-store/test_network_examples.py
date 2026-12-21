# SPDX-License-Identifier: GPL-3.0-only
"""Stage 9 acceptance tests. No surveys, Qwen server or game process required."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import network_examples as examples


@unittest.skipUnless(sys.version_info >= (3, 11) and
                     (examples.ROOT/"tools/world-builder/builder.py").is_file(),
                     "Requires Building Studio and Python 3.11+")
class NetworkExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.kit = examples.authoring.open_studio(examples.ROOT)[3]

    def test_each_direct_turn_and_every_pair_across_the_selection_edge(self):
        expected = {
            "through": (1, 1, 1), "tee": (3, 3, 3), "split": (2, 2, 4), "merge": (2, 2, 4),
            "roundabout": (8, 32, 24), "ramp": (2, 3, 9), "level_rail": (1, 1, 5)
        }
        cases = examples.examples()
        self.assertEqual(cases.keys(), expected.keys())
        for name, example in cases.items():
            with self.subTest(name=name):
                info, scene = examples.check(name, example, self.kit)
                self.assertEqual(scene["schema"], "jh.scene.v1")
                self.assertTrue(info["boundary_stable"])
                self.assertEqual((info["movements"], info["reachable"], info["forbidden"]),
                                 expected[name])
                crossings = {"level_rail": ["at_grade"], "ramp": ["clear"]}
                self.assertEqual(info["crossings"], crossings.get(name, []))

    def test_removing_no_right_turn_would_add_an_illegal_shortcut(self):
        tee = examples.examples()["tee"]
        tee["inputs"]["rules"].clear()
        with self.assertRaisesRegex(ValueError, "direct movements"):
            examples.check("tee", tee, self.kit)

    def test_inputs_and_solved_scenes_replay_without_overwriting(self):
        tee = examples.examples()["tee"]
        with TemporaryDirectory() as directory:
            out = Path(directory)/"example"
            summary = examples.run({"tee": tee}, self.kit, out)
            self.assertEqual(summary, json.loads((out/"summary.json").read_bytes()))
            tee["inputs"] = json.loads((out/"tee.inputs.json").read_bytes())
            info, scene = examples.check("tee", tee, self.kit)
            self.assertEqual(info, summary["tee"])
            self.assertEqual(scene, json.loads((out/"tee.scene.json").read_bytes()))
            tee["inputs"]["objects"]["south"]["attrs"]["width"] = "4.5"
            edited, _ = examples.check("tee", tee, self.kit)
            self.assertNotEqual(edited["scene_sha256"], info["scene_sha256"])
            with self.assertRaises(FileExistsError):
                examples.run({"tee": tee}, self.kit, out)
        with self.assertRaisesRegex(ValueError, "outside"):
            examples.run({"tee": tee}, self.kit, examples.ROOT/"test")


if __name__ == "__main__":
    unittest.main()
