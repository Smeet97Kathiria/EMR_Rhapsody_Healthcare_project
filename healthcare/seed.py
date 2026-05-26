from __future__ import annotations

from healthcare.services import InteropService


STARTER_MESSAGES = [
    "MSH|^~\\&|CERNER|HOSP|RHAPSODY|INT|202605250815||ADT^A01|MSG10001|P|2.5\r"
    "PID|1||P10001^^^MRN||Patel^Mira||19870117|F|||100 Main St^^Boston^MA^02115||555-123-8888\r"
    "PV1|1|I|5E^512^A|EL|||NPI1234^Chen^Ava|||||||||||V10001\r",
    "MSH|^~\\&|EPIC|HOSP|RHAPSODY|INT|202605250830||ORU^R01|MSG10002|P|2.5\r"
    "PID|1||P10002^^^MRN||Williams^Jordan||19790503|M|||9 Lake Ave^^Boston^MA^02116||555-222-1111\r"
    "PV1|1|I|ICU^204^B|EL|||NPI5678^Rivera^Sam|||||||||||V10002\r"
    "OBR|1||LAB10002|4548-4^Hemoglobin A1c\r"
    "OBX|1|NM|4548-4^Hemoglobin A1c||8.4|%||H|||F\r",
    "MSH|^~\\&|MEDITECH|HOSP|RHAPSODY|INT|202605250845||ADT^A08|MSG10003|P|2.5\r"
    "PID|1||P10003^^^MRN||Nguyen^Linh||19920403|F|||44 Harbor Rd^^Cambridge^MA^02139||555-0102\r"
    "PV1|1|I|3N^310^C|EL|||NPI7777^Khan^Priya|||||||||||V10003\r",
]


def seed_starter_data(service: InteropService) -> None:
    if service.db.scalar("SELECT COUNT(*) FROM messages") > 0:
        return
    for message in STARTER_MESSAGES:
        service.ingest_hl7(message, source="Rhapsody Seed Route")
