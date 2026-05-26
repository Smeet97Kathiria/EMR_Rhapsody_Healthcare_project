import unittest

from pydantic import ValidationError

from healthcare.ehr_adapters import generated_patient_payload, normalize_vendor_patient, vendor_catalog


class EhrAdapterTest(unittest.TestCase):
    def test_catalog_includes_requested_ehr_platforms(self):
        keys = {vendor["key"] for vendor in vendor_catalog()}

        self.assertTrue({"epic", "athenahealth", "nextgen", "practice-fusion", "allscripts"}.issubset(keys))

    def test_athena_payload_normalizes_to_fhir_patient(self):
        patient = normalize_vendor_patient("athenahealth", generated_patient_payload("athenahealth"))

        self.assertEqual(patient["resourceType"], "Patient")
        self.assertTrue(patient["id"].startswith("ATH-"))

    def test_nextgen_payload_normalizes_to_fhir_patient(self):
        patient = normalize_vendor_patient("nextgen", generated_patient_payload("nextgen"))

        self.assertEqual(patient["resourceType"], "Patient")
        self.assertEqual(patient["identifier"][0]["system"], "nextgen")

    def test_allscripts_alias_supports_veradigm_name(self):
        patient = normalize_vendor_patient("veradigm", generated_patient_payload("allscripts"))

        self.assertEqual(patient["resourceType"], "Patient")
        self.assertEqual(patient["identifier"][0]["system"], "allscripts-veradigm")

    def test_vendor_payload_validation_rejects_missing_required_fields(self):
        with self.assertRaises(ValidationError):
            normalize_vendor_patient("athenahealth", {"patientid": "A1"})


if __name__ == "__main__":
    unittest.main()
