import tempfile
import unittest
from pathlib import Path

from healthcare.database import Database
from healthcare.services import InteropService


class InteropServiceTest(unittest.TestCase):
    def make_service(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        db = Database(Path(temp_dir.name) / "test.db")
        return InteropService(db)

    def test_invalid_fhir_patient_is_quarantined(self):
        service = self.make_service()

        result = service.ingest_fhir_patient({"resourceType": "Patient", "id": "P1"})

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(service.metrics()["needs_review"], 1)
        self.assertEqual(service.metrics()["rejected_messages"], 1)
        self.assertEqual(service.pipeline_health()["totals"]["rejected"], 1)

    def test_valid_fhir_patient_loads_pipeline_run(self):
        service = self.make_service()

        result = service.ingest_fhir_patient(
            {
                "resourceType": "Patient",
                "id": "P2",
                "name": [{"family": "Nguyen", "given": ["Linh"]}],
                "gender": "female",
                "birthDate": "1992-04-03",
            }
        )

        self.assertEqual(result["status"], "accepted")
        self.assertEqual(service.metrics()["patients"], 1)
        self.assertEqual(service.pipeline_health()["totals"]["loaded"], 1)

    def test_each_ehr_connector_loads_a_patient(self):
        service = self.make_service()

        for vendor in ["epic", "athenahealth", "nextgen", "practice-fusion", "allscripts"]:
            result = service.generate_ehr_patient(vendor)
            self.assertEqual(result["status"], "accepted")

        self.assertEqual(service.metrics()["patients"], 5)

    def test_bad_payload_can_be_inspected_and_exception_resolved(self):
        service = self.make_service()

        result = service.generate_validation_failure()
        detail = service.message_detail(result["message_id"])
        exception = service.exception_queue()[0]

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(service.metrics()["needs_review"], 1)
        self.assertEqual(detail["status"], "rejected")
        self.assertTrue(detail["errors"])
        resolved = service.resolve_exception(exception["quarantine_id"])
        self.assertTrue(resolved["resolved"])
        self.assertEqual(service.exception_queue(), [])
        self.assertEqual(service.metrics()["needs_review"], 0)

    def test_recent_messages_can_filter_by_status_and_source(self):
        service = self.make_service()

        accepted = service.generate_ehr_patient("epic")
        rejected = service.generate_validation_failure()

        accepted_rows = service.recent_messages(source="Epic", status="accepted")
        rejected_rows = service.recent_messages(status="rejected")

        self.assertEqual(accepted_rows[0]["message_id"], accepted["message_id"])
        self.assertEqual(rejected_rows[0]["message_id"], rejected["message_id"])


if __name__ == "__main__":
    unittest.main()
