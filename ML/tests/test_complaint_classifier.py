"""
Unit tests for UrbanPulse Phase 2C dataset preprocessing, multilingual NLP complaint classifier,
confidence calibration / manual fallback, and Tamil Unicode preservation.
"""

import csv
import json
import os
import sys
import unittest

ML_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

from scripts.prepare_civicdex import canonical_dedup_key, normalize_multilingual_whitespace
from services.complaint_classifier import (
    detect_complaint_language,
    get_classifier_status,
    load_nlp_artifacts,
    predict_complaint_category,
)


class ComplaintClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_nlp_artifacts()

    def test_trained_nlp_model_loaded(self):
        status = get_classifier_status()
        self.assertTrue(status["nlpModelLoaded"])
        self.assertEqual(len(status["categories"]), 5)
        self.assertIn("Road Damage", status["categories"])
        self.assertIn("Drainage Problem", status["categories"])

    def test_tamil_unicode_preserved_and_split_leakage_zero(self):
        sample_tamil = "தெருவிளக்கு   மூன்று   நாளாக   எரியவில்லை  !"
        cleaned = normalize_multilingual_whitespace(sample_tamil)
        self.assertEqual(cleaned, "தெருவிளக்கு மூன்று நாளாக எரியவில்லை !")
        self.assertEqual(canonical_dedup_key(cleaned), "தெருவிளக்கு மூன்று நாளாக எரியவில்லை")
        self.assertEqual(detect_complaint_language(cleaned), "ta")

        # Verify CivicDex mappings cover the 5 canonical UrbanPulse categories
        with open(os.path.join(ML_DIR, "datasets", "metadata", "category_mapping.json"), "r", encoding="utf-8") as fp:
            mapping_cfg = json.load(fp)["civicdex_mapping"]
        self.assertEqual(mapping_cfg.get("roads"), "Road Damage")
        self.assertEqual(mapping_cfg.get("water_supply"), "Water Leakage")
        self.assertEqual(mapping_cfg.get("sanitation"), "Garbage Issue")
        self.assertEqual(mapping_cfg.get("drainage"), "Drainage Problem")
        self.assertEqual(mapping_cfg.get("street_lighting"), "Street Light Failure")
        self.assertNotIn("electricity", mapping_cfg)

        # Verify processed splits have zero normalized-text overlap across train/val/test
        proc_dir = os.path.join(ML_DIR, "datasets", "processed")
        splits = {}
        for split_name in ("train", "validation", "test"):
            path = os.path.join(proc_dir, f"complaint_{split_name}.csv")
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8") as fp:
                    splits[split_name] = {row["text"].lower() for row in csv.DictReader(fp)}
        if len(splits) == 3:
            self.assertEqual(len(splits["train"] & splits["test"]), 0)
            self.assertEqual(len(splits["validation"] & splits["test"]), 0)
            self.assertEqual(len(splits["train"] & splits["validation"]), 0)

    def test_english_tamil_tanglish_and_codemixed_classification(self):
        en_res = predict_complaint_category("Large deep pothole on main asphalt road causing traffic", threshold=0.45)
        self.assertEqual(en_res["processingStatus"], "CLASSIFIED")
        self.assertEqual(en_res["predicted_category"], "Road Damage")
        self.assertFalse(en_res["requires_manual_selection"])
        self.assertEqual(en_res["language"], "en")

        ta_res = predict_complaint_category("எங்கள் தெருவில் குடிநீர் குழாய் உடைந்து தண்ணீர் வீணாகிறது", threshold=0.45)
        self.assertEqual(ta_res["processingStatus"], "CLASSIFIED")
        self.assertEqual(ta_res["predicted_category"], "Water Leakage")
        self.assertEqual(ta_res["language"], "ta")

        tanglish_res = predict_complaint_category("Street light eriyala romba dark ah iruku road la", threshold=0.40)
        self.assertIn(tanglish_res["suggested_category"], ("Street Light Failure", "Road Damage"))
        self.assertEqual(tanglish_res["language"], "tanglish")

        mixed_res = predict_complaint_category("Street la garbage kuppai நிரம்பி இருக்கு", threshold=0.40)
        self.assertEqual(mixed_res["language"], "tamil-en-mixed")

    def test_empty_and_low_confidence_fallback(self):
        empty_res = predict_complaint_category("   ")
        self.assertEqual(empty_res["processingStatus"], "EMPTY_OR_TOO_SHORT")
        self.assertIsNone(empty_res["predicted_category"])
        self.assertTrue(empty_res["requires_manual_selection"])

        low_conf_res = predict_complaint_category("Issue near building block zyxwvu", threshold=0.90)
        self.assertTrue(low_conf_res["requires_manual_selection"])
        self.assertIsNone(low_conf_res["predicted_category"])
        self.assertEqual(low_conf_res["processingStatus"], "LOW_CONFIDENCE_MANUAL_REQUIRED")


if __name__ == "__main__":
    unittest.main()
