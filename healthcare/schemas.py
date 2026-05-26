from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, root_validator, validator


class PatientRecord(BaseModel):
    patient_id: str = Field(..., min_length=1)
    mrn: str = Field(..., min_length=1)
    first_name: str = Field(..., min_length=1)
    last_name: str = Field(..., min_length=1)
    gender: str = Field(..., min_length=1)
    birth_date: str = Field(..., regex=r"^\d{4}-\d{2}-\d{2}$")
    phone: str = ""
    address: str = ""

    @validator("gender", pre=True)
    def normalize_gender(cls, value: str) -> str:
        mapping = {
            "female": "F",
            "male": "M",
            "other": "O",
            "unknown": "U",
            "": "U",
        }
        text = str(value or "").strip()
        return mapping.get(text.lower(), text.upper())


class EncounterRecord(BaseModel):
    encounter_id: str = Field(..., min_length=1)
    patient_id: str = Field(..., min_length=1)
    admit_type: str = ""
    location: str = ""
    attending_provider: str = ""
    status: str = Field("active", regex=r"^(active|closed|cancelled)$")


class LabResultRecord(BaseModel):
    patient_id: str = Field(..., min_length=1)
    encounter_id: str = ""
    loinc_code: str = ""
    test_name: str = Field(..., min_length=1)
    result_value: str = Field(..., min_length=1)
    units: str = ""
    abnormal_flag: str = "N"

    @validator("abnormal_flag", pre=True)
    def normalize_abnormal_flag(cls, value: str) -> str:
        text = str(value or "N").strip().upper()
        return text if text in {"N", "H", "L", "A", "U"} else "U"


class MessageEnvelope(BaseModel):
    message_id: str = Field(..., min_length=1)
    source: str = Field(..., min_length=1)
    message_type: str = Field(..., min_length=1)
    raw_payload: str = Field(..., min_length=1)
    patient_id: str = ""
    correlation_id: str = Field(..., min_length=8)


class FhirPatientResource(BaseModel):
    resourceType: str
    id: Optional[str]
    identifier: List[Dict[str, Any]] = Field(default_factory=list)
    name: List[Dict[str, Any]] = Field(default_factory=list)
    gender: str = "unknown"
    birthDate: str = ""
    telecom: List[Dict[str, Any]] = Field(default_factory=list)
    address: List[Dict[str, Any]] = Field(default_factory=list)

    @root_validator
    def validate_patient_resource(cls, values: Dict[str, Any]) -> Dict[str, Any]:
        if values.get("resourceType") != "Patient":
            raise ValueError("Expected a FHIR Patient resource")
        if not values.get("name"):
            raise ValueError("FHIR Patient is missing a name")
        return values


class IngestionResult(BaseModel):
    ack: str
    message_id: str
    message_type: str
    status: str
    validation_score: int
    errors: List[str] = []
    correlation_id: str
    processed_at: datetime = Field(default_factory=datetime.utcnow)
