from __future__ import annotations

import random
import uuid
from datetime import datetime
from typing import Any, Iterable

from pydantic import ValidationError

from healthcare.database import Database
from healthcare.ehr_adapters import generated_patient_payload, normalize_vendor_patient, source_name, vendor_catalog
from healthcare.hl7 import parse_hl7
from healthcare.quality import patient_quality
from healthcare.schemas import (
    EncounterRecord,
    FhirPatientResource,
    IngestionResult,
    LabResultRecord,
    MessageEnvelope,
    PatientRecord,
)


class InteropService:
    def __init__(self, db: Database):
        self.db = db

    def ingest_hl7(self, raw: str, source: str = "Rhapsody Route") -> dict[str, Any]:
        correlation_id = self._correlation_id()
        run_id = self._start_pipeline_run(source)

        try:
            parsed = parse_hl7(raw)
            envelope = MessageEnvelope(
                message_id=parsed.message_id,
                source=source,
                message_type=parsed.message_type,
                raw_payload=raw,
                patient_id=parsed.patient.get("patient_id", ""),
                correlation_id=correlation_id,
            )
            patient = PatientRecord(**parsed.patient)
            encounter = EncounterRecord(**parsed.encounter) if parsed.encounter.get("encounter_id") else None
            labs = [LabResultRecord(**lab) for lab in parsed.labs]
            quality = patient_quality(patient.dict())
            status = "accepted" if quality["score"] >= 70 else "needs_review"

            self._upsert_patient(patient)
            if encounter:
                self._upsert_encounter(encounter)
            for lab in labs:
                self._insert_lab(lab)

            self._record_message(envelope, status, int(quality["score"]), quality["errors"])
            self._finish_pipeline_run(run_id, "completed", records_loaded=1 + len(labs), records_rejected=0)
            return IngestionResult(
                ack="AA" if status == "accepted" else "AE",
                message_id=envelope.message_id,
                message_type=envelope.message_type,
                status=status,
                validation_score=int(quality["score"]),
                errors=list(quality["errors"]),
                correlation_id=correlation_id,
            ).dict()
        except (ValueError, ValidationError) as exc:
            message_id = f"REJECTED-{correlation_id[-8:]}"
            reason = self._validation_error_text(exc)
            self._quarantine(correlation_id, source, "HL7", reason, raw)
            self._record_rejected_message(message_id, source, "HL7", reason, raw)
            self._finish_pipeline_run(run_id, "failed_validation", records_loaded=0, records_rejected=1)
            return IngestionResult(
                ack="AE",
                message_id=message_id,
                message_type="HL7",
                status="rejected",
                validation_score=0,
                errors=[reason],
                correlation_id=correlation_id,
            ).dict()

    def ingest_fhir_patient(self, resource: dict[str, Any]) -> dict[str, Any]:
        return self._ingest_fhir_patient(resource, source="EMR FHIR API", message_type="FHIR_Patient")

    def ingest_ehr_patient(self, vendor: str, payload: dict[str, Any]) -> dict[str, Any]:
        source = source_name(vendor)
        try:
            resource = normalize_vendor_patient(vendor, payload)
        except (ValueError, ValidationError) as exc:
            return self._reject_vendor_payload(vendor, source, payload, exc)
        return self._ingest_fhir_patient(resource, source=source, message_type=f"{source}_Patient")

    def generate_ehr_patient(self, vendor: str) -> dict[str, Any]:
        return self.ingest_ehr_patient(vendor, generated_patient_payload(vendor))

    def generate_validation_failure(self) -> dict[str, Any]:
        return self.ingest_ehr_patient("athenahealth", {"patientid": f"BAD-{random.randint(10000, 99999)}"})

    def ehr_vendors(self) -> list[dict[str, str]]:
        return vendor_catalog()

    def _ingest_fhir_patient(self, resource: dict[str, Any], source: str, message_type: str) -> dict[str, Any]:
        correlation_id = self._correlation_id()
        run_id = self._start_pipeline_run(source)

        try:
            fhir = FhirPatientResource(**resource)
            patient_id = fhir.id or f"FHIR-{uuid.uuid4().hex[:8]}"
            first_name, last_name = self._fhir_name(fhir.name)
            patient = PatientRecord(
                patient_id=patient_id,
                mrn=self._identifier(fhir.identifier) or patient_id,
                first_name=first_name,
                last_name=last_name,
                gender=fhir.gender,
                birth_date=fhir.birthDate,
                phone=self._phone(fhir.telecom),
                address=self._address(fhir.address),
            )
            quality = patient_quality(patient.dict())
            message_id = f"FHIR-{uuid.uuid4().hex[:10].upper()}"
            status = "accepted" if quality["score"] >= 70 else "needs_review"
            envelope = MessageEnvelope(
                message_id=message_id,
                source=source,
                message_type=message_type,
                raw_payload=str(resource),
                patient_id=patient_id,
                correlation_id=correlation_id,
            )

            self._upsert_patient(patient)
            self._record_message(envelope, status, int(quality["score"]), quality["errors"])
            self._finish_pipeline_run(run_id, "completed", records_loaded=1, records_rejected=0)
            return IngestionResult(
                ack="AA" if status == "accepted" else "AE",
                message_id=message_id,
                message_type=message_type,
                status=status,
                validation_score=int(quality["score"]),
                errors=list(quality["errors"]),
                correlation_id=correlation_id,
            ).dict()
        except ValidationError as exc:
            message_id = f"REJECTED-{correlation_id[-8:]}"
            reason = self._validation_error_text(exc)
            self._quarantine(correlation_id, source, message_type, reason, str(resource))
            self._record_rejected_message(message_id, source, message_type, reason, str(resource))
            self._finish_pipeline_run(run_id, "failed_validation", records_loaded=0, records_rejected=1)
            return IngestionResult(
                ack="AE",
                message_id=message_id,
                message_type=message_type,
                status="rejected",
                validation_score=0,
                errors=[reason],
                correlation_id=correlation_id,
            ).dict()

    def _reject_vendor_payload(self, vendor: str, source: str, payload: dict[str, Any], exc: Exception) -> dict[str, Any]:
        correlation_id = self._correlation_id()
        run_id = self._start_pipeline_run(source)
        message_type = f"{source}_Patient"
        message_id = f"REJECTED-{correlation_id[-8:]}"
        reason = self._validation_error_text(exc)
        self._quarantine(correlation_id, source, message_type, reason, str(payload))
        self._record_rejected_message(message_id, source, message_type, reason, str(payload))
        self._finish_pipeline_run(run_id, "failed_validation", records_loaded=0, records_rejected=1)
        return IngestionResult(
            ack="AE",
            message_id=message_id,
            message_type=message_type,
            status="rejected",
            validation_score=0,
            errors=[reason],
            correlation_id=correlation_id,
        ).dict()

    def metrics(self) -> dict[str, Any]:
        return {
            "patients": self.db.scalar("SELECT COUNT(*) FROM patients"),
            "active_encounters": self.db.scalar("SELECT COUNT(*) FROM encounters WHERE status = 'active'"),
            "messages_today": self.db.scalar("SELECT COUNT(*) FROM messages WHERE date(received_at) = date('now')"),
            "needs_review": self.db.scalar("SELECT COUNT(*) FROM quarantine_messages"),
            "rejected_messages": self.db.scalar("SELECT COUNT(*) FROM messages WHERE status = 'rejected'"),
            "avg_quality": round(self.db.scalar("SELECT COALESCE(AVG(validation_score), 0) FROM messages"), 1),
            "abnormal_labs": self.db.scalar("SELECT COUNT(*) FROM lab_results WHERE abnormal_flag IN ('H', 'L', 'A')"),
            "last_run_status": self.db.scalar(
                "SELECT COALESCE((SELECT status FROM pipeline_runs ORDER BY started_at DESC LIMIT 1), 'not_started')"
            ),
        }

    def pipeline_health(self) -> dict[str, Any]:
        recent = self.db.query(
            """
            SELECT run_id, source, status, records_loaded, records_rejected, started_at, finished_at
            FROM pipeline_runs
            ORDER BY started_at DESC
            LIMIT 6
            """
        )
        totals = self.db.query(
            """
            SELECT
                COUNT(*) AS runs,
                COALESCE(SUM(records_loaded), 0) AS loaded,
                COALESCE(SUM(records_rejected), 0) AS rejected
            FROM pipeline_runs
            """
        )[0]
        return {"recent": recent, "totals": totals}

    def exception_queue(self) -> list[dict[str, Any]]:
        rows = self.db.query(
            """
            SELECT quarantine_id, correlation_id, source, message_type, reason, created_at
            FROM quarantine_messages
            ORDER BY created_at DESC
            LIMIT 10
            """
        )
        for row in rows:
            row["reason"] = self._clean_reason(row.get("reason", ""))
        return rows

    def resolve_exception(self, quarantine_id: int) -> dict[str, Any]:
        rows = self.db.query(
            "SELECT quarantine_id, correlation_id, source, reason FROM quarantine_messages WHERE quarantine_id = ?",
            (quarantine_id,),
        )
        if not rows:
            raise ValueError("That exception is no longer in the queue")
        deleted = self.db.execute_count("DELETE FROM quarantine_messages WHERE quarantine_id = ?", (quarantine_id,))
        return {
            "resolved": bool(deleted),
            "quarantine_id": quarantine_id,
            "message": "Exception marked reviewed and removed from the active queue.",
        }

    def message_sources(self) -> list[str]:
        rows = self.db.query("SELECT DISTINCT source FROM messages ORDER BY source")
        return [row["source"] for row in rows if row.get("source")]

    def search_patients(self, q: str = "") -> list[dict[str, Any]]:
        like = f"%{q.strip()}%"
        if q.strip():
            return self.db.query(
                """
                SELECT * FROM patients
                WHERE first_name LIKE ? OR last_name LIKE ? OR mrn LIKE ?
                ORDER BY updated_at DESC
                LIMIT 25
                """,
                (like, like, like),
            )
        return self.db.query("SELECT * FROM patients ORDER BY updated_at DESC LIMIT 25")

    def recent_messages(self, source: str = "", status: str = "") -> list[dict[str, Any]]:
        conditions = []
        params: list[Any] = []
        if source:
            conditions.append("source = ?")
            params.append(source)
        if status:
            conditions.append("status = ?")
            params.append(status)
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        return self.db.query(
            """
            SELECT message_id, source, message_type, status, patient_id, validation_score, errors, received_at
            FROM messages
            {where}
            ORDER BY received_at DESC
            LIMIT 20
            """.format(where=where),
            tuple(params),
        )

    def message_detail(self, message_id: str) -> dict[str, Any]:
        rows = self.db.query(
            """
            SELECT message_id, source, message_type, status, patient_id, validation_score, errors, raw_payload, received_at
            FROM messages
            WHERE message_id = ?
            """,
            (message_id,),
        )
        if not rows:
            raise ValueError("Message was not found")
        detail = rows[0]
        detail["errors"] = [
            self._clean_reason(item.strip()) for item in str(detail.get("errors") or "").split(";") if item.strip()
        ]
        return detail

    def lab_trends(self) -> list[dict[str, Any]]:
        return self.db.query(
            """
            SELECT test_name, abnormal_flag, COUNT(*) AS count
            FROM lab_results
            GROUP BY test_name, abnormal_flag
            ORDER BY test_name
            """
        )

    def quality_report(self) -> list[dict[str, Any]]:
        return self.db.query(
            """
            SELECT status, COUNT(*) AS count, ROUND(AVG(validation_score), 1) AS avg_score
            FROM messages
            GROUP BY status
            ORDER BY avg_score DESC
            """
        )

    def generate_rhapsody_message(self) -> dict[str, Any]:
        first = random.choice(["Mira", "Jordan", "Linh", "Ava", "Noah", "Sofia"])
        last = random.choice(["Patel", "Williams", "Nguyen", "Chen", "Garcia", "Singh"])
        patient_id = f"P{random.randint(20000, 99999)}"
        msg_id = f"MSG{random.randint(200000, 999999)}"
        test = random.choice(
            [
                ("718-7", "Hemoglobin", "13.4", "g/dL", "N"),
                ("4548-4", "A1c", "8.2", "%", "H"),
                ("2951-2", "Sodium", "132", "mmol/L", "L"),
            ]
        )
        raw = (
            f"MSH|^~\\&|EPIC|HOSP|RHAPSODY|INT|{datetime.now():%Y%m%d%H%M}||ORU^R01|{msg_id}|P|2.5\r"
            f"PID|1||{patient_id}^^^MRN||{last}^{first}||19890412|F|||22 Care Way^^Boston^MA^02111||555-0199\r"
            f"PV1|1|I|4W^401^B|EL|||NPI5678^Rivera^Sam|||||||||||V{patient_id}\r"
            f"OBR|1||LAB{msg_id}|{test[0]}^{test[1]}\r"
            f"OBX|1|NM|{test[0]}^{test[1]}||{test[2]}|{test[3]}||{test[4]}|||F\r"
        )
        return self.ingest_hl7(raw, source="Rhapsody Intake Route")

    def _upsert_patient(self, patient: PatientRecord) -> None:
        self.db.execute(
            """
            INSERT OR REPLACE INTO patients
            (patient_id, mrn, first_name, last_name, gender, birth_date, phone, address, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                patient.patient_id,
                patient.mrn,
                patient.first_name,
                patient.last_name,
                patient.gender,
                patient.birth_date,
                patient.phone,
                patient.address,
            ),
        )

    def _upsert_encounter(self, encounter: EncounterRecord) -> None:
        self.db.execute(
            """
            INSERT OR REPLACE INTO encounters
            (encounter_id, patient_id, admit_type, location, attending_provider, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                encounter.encounter_id,
                encounter.patient_id,
                encounter.admit_type,
                encounter.location,
                encounter.attending_provider,
                encounter.status,
            ),
        )

    def _insert_lab(self, lab: LabResultRecord) -> None:
        self.db.execute(
            """
            INSERT INTO lab_results (patient_id, encounter_id, loinc_code, test_name, result_value, units, abnormal_flag)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lab.patient_id,
                lab.encounter_id,
                lab.loinc_code,
                lab.test_name,
                lab.result_value,
                lab.units,
                lab.abnormal_flag,
            ),
        )

    def _record_message(self, envelope: MessageEnvelope, status: str, score: int, errors: Iterable[str]) -> None:
        self.db.execute(
            """
            INSERT OR REPLACE INTO messages
            (message_id, source, message_type, status, patient_id, validation_score, errors, raw_payload, received_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                envelope.message_id,
                envelope.source,
                envelope.message_type,
                status,
                envelope.patient_id,
                score,
                "; ".join(errors),
                envelope.raw_payload,
            ),
        )

    def _record_rejected_message(self, message_id: str, source: str, message_type: str, reason: str, raw_payload: str) -> None:
        self.db.execute(
            """
            INSERT OR REPLACE INTO messages
            (message_id, source, message_type, status, patient_id, validation_score, errors, raw_payload, received_at)
            VALUES (?, ?, ?, 'rejected', '', 0, ?, ?, CURRENT_TIMESTAMP)
            """,
            (message_id, source, message_type, reason, raw_payload),
        )

    def _quarantine(self, correlation_id: str, source: str, message_type: str, reason: str, raw_payload: str) -> None:
        self.db.execute(
            """
            INSERT INTO quarantine_messages (correlation_id, source, message_type, reason, raw_payload)
            VALUES (?, ?, ?, ?, ?)
            """,
            (correlation_id, source, message_type, reason, raw_payload),
        )

    def _start_pipeline_run(self, source: str) -> str:
        run_id = self._correlation_id()
        self.db.execute(
            """
            INSERT INTO pipeline_runs (run_id, source, status, records_loaded, records_rejected)
            VALUES (?, ?, 'running', 0, 0)
            """,
            (run_id, source),
        )
        return run_id

    def _finish_pipeline_run(self, run_id: str, status: str, records_loaded: int, records_rejected: int) -> None:
        self.db.execute(
            """
            UPDATE pipeline_runs
            SET status = ?, records_loaded = ?, records_rejected = ?, finished_at = CURRENT_TIMESTAMP
            WHERE run_id = ?
            """,
            (status, records_loaded, records_rejected, run_id),
        )

    def _identifier(self, identifiers: list[dict[str, Any]]) -> str:
        return identifiers[0].get("value", "") if identifiers else ""

    def _fhir_name(self, names: list[dict[str, Any]]) -> tuple[str, str]:
        name = names[0] if names else {}
        first_name = " ".join(name.get("given", []))
        return first_name, name.get("family", "")

    def _phone(self, telecom: list[dict[str, Any]]) -> str:
        for item in telecom:
            if item.get("system") == "phone":
                return item.get("value", "")
        return ""

    def _address(self, addresses: list[dict[str, Any]]) -> str:
        if not addresses:
            return ""
        address = addresses[0]
        parts = address.get("line", []) + [address.get("city", ""), address.get("state", ""), address.get("postalCode", "")]
        return " ".join(part for part in parts if part)

    def _validation_error_text(self, exc: Exception) -> str:
        if isinstance(exc, ValidationError):
            messages = []
            for err in exc.errors():
                location = ".".join(str(part) for part in err["loc"] if part != "__root__")
                messages.append(f"{location}: {err['msg']}" if location else err["msg"])
            return "; ".join(messages)
        return str(exc)

    def _clean_reason(self, reason: str) -> str:
        return str(reason or "").replace("__root__: ", "")

    def _correlation_id(self) -> str:
        return uuid.uuid4().hex
