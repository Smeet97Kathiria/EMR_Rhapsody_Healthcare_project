import unittest

from healthcare.quality import patient_quality


class PatientQualityTest(unittest.TestCase):
    def test_patient_quality_scores_complete_patient_high(self):
        result = patient_quality(
            {
                "patient_id": "P1",
                "mrn": "P1",
                "first_name": "Mira",
                "last_name": "Patel",
                "birth_date": "1987-01-17",
                "gender": "F",
            }
        )

        self.assertEqual(result["score"], 100)
        self.assertEqual(result["errors"], [])

    def test_patient_quality_flags_missing_fields(self):
        result = patient_quality({"patient_id": "P1", "mrn": "P1"})

        self.assertLess(result["score"], 70)
        self.assertIn("Missing first_name", result["errors"])


if __name__ == "__main__":
    unittest.main()
