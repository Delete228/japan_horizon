"""Commercial frontage, source pairing and publishing regressions.

SPDX-License-Identifier: GPL-3.0-only
"""

import json
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

from builder import example, generate
from traits import EXAMPLES, companion
from world_builder import run


def build(record, doc):
    return generate(record, traits=doc, world_key="japan_horizon")


def has_art(result, prefix):
    return any(m.startswith(prefix) for m, _ in result["geometry"]["near"].groups)


class TraitShopTests(unittest.TestCase):
    def test_zero_clearance_example_has_flush_abstract_fascia_and_one_entry(self):
        record = example("shop_front")
        doc = json.loads((EXAMPLES / "shop_front.traits.json").read_bytes())
        result = build(record, doc)
        for key in (
            "storefront.glazing_ratio",
            "storefront.display_density",
            "signs.fascia_height_m",
        ):
            self.assertEqual(result["trait_status"][key]["status"], "applied")
        for key in ("signs.blade_width_m", "storefront.awning"):
            self.assertEqual(result["trait_status"][key]["status"], "omitted")
        self.assertFalse(has_art(result, "ad_"))
        self.assertTrue(has_art(result, "shop_"))
        self.assertEqual(len(result["sockets"]), 1)
        self.assertTrue(all(mesh.bounds()[1][2] <= 0 for mesh in result["geometry"].values()))
        doc["values"]["signs.format"] = "none"
        off = build(record, doc)
        self.assertNotEqual(result["geometry"]["near"].groups, off["geometry"]["near"].groups)
        self.assertEqual(result["sockets"], off["sockets"])

    def test_upper_occupants_and_lettering_gate_posters_and_blades(self):
        record = example("tile_office")
        record["use"] = "retail"
        record["build"].setdefault("params", {})["margin_m"] = 1.95
        doc = companion(record, "akihabara")
        doc["values"]["signs.poster_ratio"] = 1
        doc["values"]["signs.panel_count"] = 24
        art = build(record, doc)
        for prefix in ("ad_p", "ad_v", "ad_h"):
            self.assertTrue(has_art(art, prefix), prefix)
        self.assertEqual(art["trait_status"]["signs.roof_board"]["status"], "applied")
        for lettering in ("none", "abstract"):
            doc["values"]["signs.lettering"] = lettering
            plain = build(record, doc)
            self.assertFalse(has_art(plain, "ad_"))
            self.assertEqual(art["sockets"], plain["sockets"])
        doc["values"]["signs.lettering"] = "reviewed"
        doc["values"]["signs.panel_count"] = 1
        single = build(record, doc)
        self.assertLessEqual(
            sum(1 for m, _ in single["geometry"]["near"].groups if m.startswith("ad_")), 1
        )
        doc["values"]["signs.density"] = 0
        self.assertFalse(has_art(build(record, doc), "ad_"))
        record["use"] = "office"
        self.assertFalse(has_art(build(record, companion(record, "akihabara")), "ad_"))

    def test_an_occupied_shop_can_be_closed_without_removing_the_entrance(self):
        record = example("corner_store")
        doc = companion(record, "chiba")
        active = build(record, doc)
        doc["values"].update(
            {
                "storefront.type": "shutter",
                "storefront.shutters": "slatted",
                "storefront.lanterns": 8,
            }
        )
        closed = build(record, doc)
        self.assertEqual(active["sockets"], closed["sockets"])
        self.assertTrue(has_art(closed, "shutter_01"))
        self.assertFalse(has_art(closed, "shop_"))
        self.assertFalse(has_art(closed, "ad_"))
        doc["values"]["storefront.type"] = "none"
        blank = build(record, doc)
        self.assertFalse(has_art(blank, "shutter_01"))
        self.assertFalse(has_art(blank, "shop_"))
        self.assertEqual(blank["sockets"], active["sockets"])
        self.assertEqual(blank["frontage_requests"]["frontage.forecourt"], "paved")
        self.assertEqual(blank["trait_status"]["frontage.forecourt"]["status"], "deferred")

    def test_cli_auto_pair_explicit_source_and_plain_site(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            site = root / "sites" / "b_shop_demo.json"
            traits = root / "traits" / site.name
            site.parent.mkdir()
            traits.parent.mkdir()
            site.write_bytes((EXAMPLES / "shop_front.site.json").read_bytes())
            args = Namespace(
                action="generate",
                example=None,
                edit=None,
                record=site,
                traits=None,
                output=None,
                world_key="japan_horizon",
            )
            self.assertNotIn("trait_status", run(args))
            traits.write_bytes((EXAMPLES / "shop_front.traits.json").read_bytes())
            args.output = root / "out"
            automatic = run(args)
            self.assertEqual(
                json.loads((args.output / "traits.json").read_bytes()),
                json.loads(traits.read_bytes()),
            )
            args.traits = traits
            args.output = None
            self.assertEqual(automatic, run(args))
            traits.write_text('{"schema":"jh.traits.v1","schema":"duplicate"}')
            with self.assertRaisesRegex(ValueError, "duplicate field"):
                run(args)
