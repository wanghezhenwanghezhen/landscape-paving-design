"""Exercise the portable water/grass/hardscape entry on the independent reading garden."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from shapely.geometry import box, mapping

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from ground_layers import plan


class TestGroundLayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.garden=json.loads((ROOT/"examples/reading-garden-layers.json").read_bytes())

    def test_reading_garden(self):
        result=plan(self.garden)
        self.assertTrue(result["ok"],result["errors"])
        pool=result["measures"]["reading-garden-rill"]
        self.assertAlmostEqual(pool["surface_m2"],2.88)
        self.assertAlmostEqual(pool["bed_min_depth_m"],0.08)
        self.assertAlmostEqual(pool["bed_max_depth_m"],0.15)
        self.assertAlmostEqual(pool["unbanked_m"],0)
        self.assertEqual(result["measures"]["sheltered-seat-lawn"]["clumps"],1)

    def test_bed_above_surface(self):
        altered=deepcopy(self.garden)
        altered["water"][0]["bed_z_range_m"][1]=0
        self.assertIn("reading-garden-rill:depth",plan(altered)["errors"])

    def test_sloping_sides_require_both_submerged_faces(self):
        altered = deepcopy(self.garden)
        pool = altered["water"][0]
        pool["bed"] = mapping(box(2.4, 2, 4.4, 3.2))
        pool["submerged_slopes"] = [mapping(box(2.2, 2, 2.4, 3.2)), mapping(box(4.4, 2, 4.6, 3.2))]
        self.assertTrue(plan(altered)["ok"])
        pool["submerged_slopes"].pop()
        self.assertIn("reading-garden-rill:bed-surface-footprint", plan(altered)["errors"])

    def test_clump_crosses_the_water(self):
        altered=deepcopy(self.garden)
        altered["grass"][0]["clump_footprints"][0]=self.garden["water"][0]["surface"]
        self.assertIn("morning-sun-lawn:clump-outside",plan(altered)["errors"])

    def test_clear_surface_blocks_pool(self):
        altered=deepcopy(self.garden)
        altered["clear"][0]["geometry"]=self.garden["water"][0]["surface"]
        self.assertIn("reading-garden-rill:enters:reading-room-approach",plan(altered)["errors"])


if __name__=="__main__":
    unittest.main()
