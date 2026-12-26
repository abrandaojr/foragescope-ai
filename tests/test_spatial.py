import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "codes"))
from engine import evaluate
from spatial import DATA, admin1_catalog, analyze, finest_grids, brazil_crs, get_area, metadata

CATALOG=json.loads((ROOT / "config/species.json").read_text())


class SpatialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=analyze({"country":"BRA","resolution_km":50},CATALOG)

    def test_real_map_has_environmental_cells(self):
        self.assertGreater(self.base["summary"]["cells"],2500)
        self.assertGreater(self.base["summary"]["candidate_cells"],0)
        self.assertEqual(self.base["crs"],"BR_BDC_2")
        self.assertEqual(brazil_crs().to_dict()["lat_1"],-2)

    def test_missing_values_not_filled_with_zero(self):
        for feature in self.base["features"]:
            p=feature["properties"]
            self.assertGreaterEqual(p["rain"],0)
            self.assertGreater(p["ph"],0)
            self.assertLessEqual(p["ph"],14)
            self.assertIn(p["pasture"],[0,1,2])

    def test_natural_areas_not_default_planting_land(self):
        for f in self.base["features"]:
            if f["properties"]["pasture"]!=1:
                self.assertFalse(f["properties"]["eligible"])
                self.assertFalse(f["properties"]["best"])

    def test_summary_counts_close(self):
        s=self.base["summary"]
        self.assertEqual(s["candidate_cells"]+s["filtered"],s["cells"])
        self.assertEqual(sum(s["best_counts"].values()),s["candidate_cells"])

    def test_scenario_changes_data_without_overwriting_observations(self):
        changed=analyze({"country":"BRA","resolution_km":50,"rain_multiplier":.5,"ph_shift":.5},CATALOG)
        for original,new in zip(self.base["features"],changed["features"]):
            self.assertEqual(original["properties"]["rain"],new["properties"]["rain"])
            self.assertAlmostEqual(new["properties"]["scenario_rain"],original["properties"]["rain"]*.5,delta=.11)

    def test_drawn_area_and_foreign_crs(self):
        small=analyze({"country":"BRA","bounds":[-51,-14,-47,-10],"resolution_km":25},CATALOG)
        self.assertGreater(small["summary"]["cells"],0)
        self.assertLess(small["summary"]["cells"],500)
        kenya=analyze({"country":"KEN","resolution_km":50},CATALOG)
        self.assertEqual(kenya["crs"],"EPSG:6933")
        self.assertGreater(kenya["summary"]["cells"],0)

    def test_invalid_geometry_and_settings(self):
        for settings in [{"country":"INVALID"},{"country":"BRA","bounds":[1,2,3]},{"country":"BRA","bounds":[-40,-10,-50,-5]},{"country":"BRA","bounds":[10,10,20,20]}]:
            with self.subTest(settings=settings),self.assertRaises(ValueError):get_area(settings)
        for settings in [{"resolution_km":1},{"rain_multiplier":0},{"pasture":"wrong"}]:
            with self.subTest(settings=settings),self.assertRaises(ValueError):analyze(settings,CATALOG)

    def test_soil_checksum_matches_provider(self):
        path=DATA / "inputs/phh2o_0-5cm_mean_5000.tif"
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),"a74bc7e8551e8e281f7abb9cfc4fe3d60a72717c8cb131f7feb51b43a893c8c9")

    def test_photos_have_license_credit_and_source(self):
        photos=metadata()["photos"]
        self.assertEqual(len(photos),4)
        for photo in photos:
            self.assertTrue(photo["author"])
            self.assertTrue(photo["license_url"].startswith("https://creativecommons.org/"))
            self.assertFalse(photo["modified"])

    def test_global_view_preserves_coverage_gaps(self):
        world=analyze({"country":"WORLD","resolution_km":250},CATALOG)
        self.assertGreater(world["summary"]["cells"],0)
        self.assertGreater(world["summary"]["no_data"],0)
        self.assertEqual(len(world["missing_features"]),world["summary"]["no_data"])
        self.assertEqual(world["crs"],"EPSG:6933")

    def test_limiting_map_uses_known_profile_factors(self):
        allowed={"Annual rainfall","pH","Drainage","Fertility","Dry season","Several factors","Insufficient evidence","No assessed constraint"}
        for feature in self.base["features"]:
            factors=feature["properties"]["limiting"]
            self.assertEqual(set(factors),{"brizantha","humidicola","buffel","maximus_tm"})
            self.assertTrue(set(factors.values()).issubset(allowed))

    def test_tied_limiting_factors_are_not_reduced_to_one(self):
        # Buffel between 750 and 1,000 mm, below pH 7 and under medium fertility has three equal caveats.
        kenya=analyze({"country":"KEN","resolution_km":25},CATALOG)
        cells=[f["properties"] for f in kenya["features"] if 750<f["properties"]["scenario_rain"]<1000 and 5.5<f["properties"]["scenario_ph"]<6.9]
        self.assertTrue(cells)
        self.assertEqual({c["limiting"]["buffel"] for c in cells},{"Several factors"})

    def test_shared_classes_match_the_engine_cell_by_cell(self):
        data=analyze({"country":"KEN","resolution_km":10,"rain_multiplier":1.7,"ph_shift":-.6,"dry_months":7},CATALOG)
        for f in data["features"][::7]:
            p=f["properties"];direct=evaluate(p["environment"],CATALOG)["profiles"]
            self.assertEqual(p["ranks"],{x["id"]:x["rank"] for x in direct})
            if p["eligible"]:self.assertEqual(p["best"],[x["id"] for x in direct if x["winner"]])

    def test_ten_km_grid_and_interactive_limit(self):
        grids=finest_grids();self.assertEqual(grids["KEN"],10);self.assertEqual(grids["BRA"],25)
        for code in ["KEN","BRA"]:
            self.assertGreater(analyze({"country":code,"resolution_km":grids[code]},CATALOG)["summary"]["cells"],5000)
        with self.assertRaisesRegex(ValueError,"too large"):analyze({"country":"BRA","resolution_km":10},CATALOG)

    def test_island_units_missing_from_coarse_outline_are_available(self):
        unit=next(u for u in admin1_catalog("TZA") if u["name"]=="Kaskazini-Unguja")
        self.assertFalse(get_area({"country":"TZA","admin1":unit["id"]})[1].is_empty)

    def test_administrative_labels_are_named_and_unique(self):
        for country in ["LVA","MEX","IRL","KEN"]:
            labels=[u["label"] for u in admin1_catalog(country)]
            self.assertEqual(len(labels),len(set(labels)),country)
            self.assertNotIn("nan",labels)


if __name__=="__main__":unittest.main()
