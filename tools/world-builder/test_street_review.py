"""Exercise the same inputs as the editor and validate every offline frame payload."""

import base64
import contextlib
import io
import json
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from builder import example, generate
from gallery import catalog
from kit import Kit
from records import PROFILES
from street_review import PROCEDURAL, VERTEX, bake, pack
from streets import VIEWS, scene


class StreetReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit()

    def test_each_editable_style_has_valid_street_controls(self):
        info = catalog(self.kit)
        self.assertEqual(set(VIEWS), set(PROFILES))
        self.assertEqual(len(PROFILES), 15)
        for style in self.kit.styles:
            with self.subTest(style=style):
                record = info["examples"][style]
                pair = info["traitExamples"][style]
                self.assertIn(pair["profile"], info["traitProfiles"])
                self.assertEqual(set(pair["values"]), set(info["traitFields"]))
                result = generate(record, self.kit, traits=pair)
                self.assertEqual(result["sockets"], generate(example(style), self.kit)["sockets"])
                self.assertTrue(result["geometry"]["near"])

    def test_controls_are_strict(self):
        for invalid in (
            False,
            None,
            {},
            {"profile": "other"},
            {"profile": "ginza", "typo": 0},
            {"profile": "yanaka", "windows": -1},
            {"profile": "toyosu", "lights": 101},
            {"profile": "danchi", "balconies": True},
            {"profile": "akihabara", "signs": 0.5},
        ):
            with self.subTest(settings=invalid):
                record = example("shop_stack")
                record["appearance"] = {"streetscape": invalid}
                with self.assertRaisesRegex(ValueError, "appearance"):
                    generate(record, self.kit)

    def test_standalone_review(self):
        with TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            out = Path(tmp) / "review.html"
            bake(out)
            html = out.read_text(encoding="utf-8")
        self.assertNotIn("/*VIEWER*/", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        payload = json.loads(html.split('id="data">')[1].split("</script>")[0])
        self.assertEqual([page["key"] for page in payload["pages"]], list(VIEWS))
        self.assertTrue(
            all(image.startswith("data:image/png;base64,") for image in payload["images"].values())
        )
        for page in payload["pages"]:
            with self.subTest(location=page["name"]):
                self.assertGreaterEqual(page["buildings"], 3)
                first, second = page["views"]
                self.assertNotEqual(first[:3], second[:3])
                self.assertTrue(all(len(v) == 7 and 30 < v[6] < 90 for v in page["views"]))
                count = 0
                for material, start, size in page["batches"]:
                    self.assertTrue(material in PROCEDURAL or material in payload["images"])
                    self.assertEqual(start, count)
                    self.assertEqual(size % 3, 0)
                    count += size
                vertices = zlib.decompress(base64.b64decode(page["data"], validate=True))
                self.assertEqual(len(vertices), VERTEX.size * count)
        self.assertEqual(pack(scene("akihabara", self.kit)[0])[1], payload["pages"][0]["data"])


if __name__ == "__main__":
    unittest.main()
