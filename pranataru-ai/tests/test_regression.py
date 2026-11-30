import asyncio
import unittest
from app.services.confidence_scorer import compute_confidence
from app.services.orchestrator import _generate_template_reasoning
from app.services.plant_advisor import get_llm_saran


class AiRegressionTest(unittest.TestCase):
    def test_compute_confidence_accepts_list_area_field(self):
        plant = {
            "nama": "Ketapang",
            "namaLatin": "Terminalia catappa",
            "area": ["kota", "pantai"],
            "kategori": ["peneduh", "konservasi"],
            "manfaat": "Penyerap polusi udara dan peneduh jalan raya.",
        }
        score, breakdown = compute_confidence(
            plant=plant,
            area_type="kota",
            soil_desc="kering",
            moist_desc="kering",
            elevation=25.0,
        )
        self.assertGreater(score, 0.0)
        self.assertLessEqual(score, 1.0)
        self.assertIn("area_match", breakdown)

    def test_template_reasoning_handles_scalar_or_missing_gee_features(self):
        rf_result = {"score": 78.5, "status": "Tinggi"}
        features = {"pm25_avg": 62.0, "ndvi_value": 0.18, "elevation": 120.0}
        res = _generate_template_reasoning(rf_result, "kota", features)
        self.assertEqual(res["status"], "Tinggi")
        self.assertGreater(len(res["recommendations"]), 0)

    def test_get_llm_saran_returns_journal_fallback_when_llm_offline(self):
        res = asyncio.run(
            get_llm_saran("kota", "kering", "full sun", "kering", [], elevation=30.0)
        )
        self.assertIsNotNone(res)
        self.assertIn("recommendations", res)
        self.assertGreater(len(res["recommendations"]), 0)


if __name__ == "__main__":
    unittest.main()
