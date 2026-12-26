import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "codes"))
from engine import evaluate, evaluate_csv, interval, validate

CATALOG = json.loads((ROOT / "config/species.json").read_text())
ENV = {"name": "Test", "rain_min_mm": 1500, "rain_max_mm": 1800, "ph_min": 5, "ph_max": 6, "dry_months": 3, "drainage": "well", "fertility": "medium"}


class EngineTests(unittest.TestCase):
    def result(self, **changes):
        return evaluate({**ENV, **changes}, CATALOG)

    def profile(self, result, ident):
        return next(p for p in result["profiles"] if p["id"] == ident)

    def test_preserves_ties(self):
        result = self.result()
        self.assertEqual(set(result["winners"]), {"Urochloa brizantha", "Urochloa humidicola"})

    def test_semiarid_environment_selects_buffel_as_screening(self):
        result = self.result(rain_min_mm=400, rain_max_mm=600, ph_min=7, ph_max=8, dry_months=7, fertility="high")
        self.assertEqual(result["winners"], ["Cenchrus ciliaris"])
        buffel = self.profile(result, "buffel")
        self.assertIsNone(buffel["factors"][-1]["grade"])
        self.assertTrue(buffel["complete"])

    def test_missing_ph_rule_prevents_maximus_selection(self):
        profile = self.profile(self.result(fertility="high"), "maximus_tm")
        self.assertEqual(profile["status"], "Insufficient evidence")
        self.assertFalse(profile["winner"])

    def test_drainage_changes_selection(self):
        self.assertEqual(self.result(drainage="poor")["winners"], ["Urochloa humidicola"])
        self.assertEqual(self.result(drainage="flooded")["winners"], [])

    def test_partial_overlap_is_not_full_match(self):
        profile = self.profile(self.result(rain_min_mm=500, rain_max_mm=1600), "brizantha")
        self.assertEqual(profile["rank"], 0)
        self.assertFalse(profile["winner"])

    def test_boundary_contact_is_partial(self):
        profile = self.profile(self.result(rain_min_mm=500, rain_max_mm=1500), "brizantha")
        self.assertEqual(profile["rank"], 0)

    def test_exact_boundary_value_is_contained(self):
        profile = self.profile(self.result(rain_min_mm=1500, rain_max_mm=1500), "brizantha")
        self.assertEqual(profile["factors"][0]["grade"], 2)

    def test_no_compensation_for_incompatibility(self):
        profile = self.profile(self.result(drainage="poor", fertility="high"), "brizantha")
        self.assertEqual(profile["rank"], -1)

    def test_humidicola_joint_drought_caveat(self):
        dry = self.profile(self.result(rain_min_mm=1200, rain_max_mm=1400, dry_months=8), "humidicola")
        wet = self.profile(self.result(rain_min_mm=1800, rain_max_mm=2000, dry_months=8), "humidicola")
        self.assertEqual(dry["rank"], 1)
        self.assertEqual(wet["rank"], 2)

    def test_documented_dry_limit_lowers_class(self):
        self.assertEqual(self.profile(self.result(dry_months=7), "brizantha")["rank"], -1)

    def test_missing_environment_has_no_winner(self):
        result = self.result(ph_min="", ph_max="")
        self.assertEqual(result["winners"], [])
        self.assertIsNone(self.profile(result, "brizantha")["rank"])

    def test_unknown_drainage_has_no_winner(self):
        self.assertEqual(self.result(drainage="unknown")["winners"], [])

    def test_blank_does_not_become_zero(self):
        self.assertIsNone(validate({**ENV, "rain_min_mm": ""})["rain_min_mm"])
        self.assertEqual(validate({**ENV, "rain_min_mm": 0})["rain_min_mm"], 0)

    def test_invalid_numbers_rejected(self):
        for value in [math.nan, math.inf, -1, 12001, True, "abc"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.result(rain_min_mm=value)

    def test_invalid_intervals_and_categories_rejected(self):
        for change in [{"rain_min_mm": 3000}, {"ph_min": 9}, {"drainage": "invalid"}, {"dry_months": 13}, {"fertility": "invalid"}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.result(**change)

    def test_input_catalog_not_mutated(self):
        before = copy.deepcopy(CATALOG)
        self.result()
        self.assertEqual(before, CATALOG)

    def test_extended_range_has_caveat(self):
        profile = self.profile(self.result(rain_min_mm=800, rain_max_mm=900, ph_min=7, ph_max=8, fertility="high"), "buffel")
        self.assertEqual(profile["rank"], 1)

    def test_csv_multiple_environments_and_provenance(self):
        text = "name,rain_min_mm,rain_max_mm,ph_min,ph_max,dry_months,drainage,fertility,source,period\nA,1500,1800,5,6,3,well,medium,simulation,none\nB,400,600,7,8,7,well,high,simulation,none\n"
        rows = evaluate_csv("\ufeff" + text, CATALOG)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["winners"], ["Cenchrus ciliaris"])
        self.assertEqual(rows[1]["environment"]["source"], "simulation")

    def test_csv_wrong_header_empty_extra_fields_and_limit(self):
        header = "name,rain_min_mm,rain_max_mm,ph_min,ph_max,dry_months,drainage,fertility\n"
        for text in ["name\nA", header, header + "A,1,2,3,4,5,well,high,extra\n", header + "A,1500,1800,5,6,3,well,medium\n" * 501]:
            with self.subTest(length=len(text)), self.assertRaises(ValueError):
                evaluate_csv(text, CATALOG)

    def test_csv_errors_identify_line(self):
        text = "name,rain_min_mm,rain_max_mm,ph_min,ph_max,dry_months,drainage,fertility\nA,3000,1000,5,6,3,well,medium\n"
        with self.assertRaisesRegex(ValueError, "Row 2"):
            evaluate_csv(text, CATALOG)


if __name__ == "__main__":
    unittest.main()
