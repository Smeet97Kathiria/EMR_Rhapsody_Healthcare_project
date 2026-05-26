import unittest

from healthcare.hl7 import parse_hl7


class HL7ParserTest(unittest.TestCase):
    def test_parse_adt_patient_and_encounter(self):
        raw = (
            "MSH|^~\\&|EPIC|HOSP|RHAPSODY|INT|202605250830||ADT^A01|MSG90001|P|2.5\r"
            "PID|1||P90001^^^MRN||Patel^Mira||19870117|F|||100 Main St^^Boston^MA^02115||555-123-8888\r"
            "PV1|1|I|5E^512^A|EL|||NPI1234^Chen^Ava|||||||||||V90001\r"
        )

        parsed = parse_hl7(raw)

        self.assertEqual(parsed.message_id, "MSG90001")
        self.assertEqual(parsed.message_type, "ADT_A01")
        self.assertEqual(parsed.patient["first_name"], "Mira")
        self.assertEqual(parsed.patient["birth_date"], "1987-01-17")
        self.assertEqual(parsed.encounter["location"], "5E-512-A")

    def test_parse_oru_lab(self):
        raw = (
            "MSH|^~\\&|EPIC|HOSP|RHAPSODY|INT|202605250830||ORU^R01|MSG90002|P|2.5\r"
            "PID|1||P90002^^^MRN||Williams^Jordan||19790503|M|||||555-222-1111\r"
            "OBR|1||LAB90002|4548-4^Hemoglobin A1c\r"
            "OBX|1|NM|4548-4^Hemoglobin A1c||8.4|%||H|||F\r"
        )

        parsed = parse_hl7(raw)

        self.assertEqual(parsed.labs[0]["test_name"], "Hemoglobin A1c")
        self.assertEqual(parsed.labs[0]["abnormal_flag"], "H")


if __name__ == "__main__":
    unittest.main()
