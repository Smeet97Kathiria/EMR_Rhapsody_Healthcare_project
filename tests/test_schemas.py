import unittest

from pydantic import ValidationError

from healthcare.schemas import FhirPatientResource, PatientRecord


class PydanticSchemaTest(unittest.TestCase):
    def test_patient_record_normalizes_fhir_gender(self):
        patient = PatientRecord(
            patient_id="P1",
            mrn="P1",
            first_name="Mira",
            last_name="Patel",
            birth_date="1987-01-17",
            gender="female",
        )

        self.assertEqual(patient.gender, "F")

    def test_patient_record_rejects_unusable_birth_date(self):
        with self.assertRaises(ValidationError):
            PatientRecord(
                patient_id="P1",
                mrn="P1",
                first_name="Mira",
                last_name="Patel",
                birth_date="19870117",
                gender="F",
            )

    def test_fhir_patient_requires_patient_resource(self):
        with self.assertRaises(ValidationError):
            FhirPatientResource(resourceType="Observation", name=[{"family": "Patel"}])


if __name__ == "__main__":
    unittest.main()
