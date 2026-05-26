from __future__ import annotations

import random
from typing import Any, Callable, Dict, List

from pydantic import BaseModel, Field, ValidationError, validator


class VendorAdapter(BaseModel):
    key: str
    display_name: str
    connection_type: str
    auth_model: str
    best_use: str
    sample_endpoint: str
    mapper: Callable[[Dict[str, Any]], Dict[str, Any]]
    generated_payload: Callable[[], Dict[str, Any]]

    class Config:
        arbitrary_types_allowed = True


class AthenaPatientPayload(BaseModel):
    patientid: str = Field(..., min_length=1)
    firstname: str = Field(..., min_length=1)
    lastname: str = Field(..., min_length=1)
    dob: str = Field(..., regex=r"^\d{4}-\d{2}-\d{2}$")
    sex: str = "unknown"
    mobilephone: str = ""
    address1: str = ""
    city: str = ""
    state: str = ""
    zip: str = ""


class NextGenPatientPayload(BaseModel):
    personId: str = Field(..., min_length=1)
    medicalRecordNumber: str = Field(..., min_length=1)
    firstName: str = Field(..., min_length=1)
    lastName: str = Field(..., min_length=1)
    dateOfBirth: str = Field(..., regex=r"^\d{4}-\d{2}-\d{2}$")
    gender: str = "unknown"
    phones: List[Dict[str, Any]] = Field(default_factory=list)
    address: Dict[str, Any] = Field(default_factory=dict)


class AllscriptsUnityPatientPayload(BaseModel):
    ID: str = Field(..., min_length=1)
    MRN: str = Field(..., min_length=1)
    FirstName: str = Field(..., min_length=1)
    LastName: str = Field(..., min_length=1)
    DateOfBirth: str = Field(..., regex=r"^\d{4}-\d{2}-\d{2}$")
    Gender: str = "unknown"
    Phone: str = ""
    Address: Dict[str, Any] = Field(default_factory=dict)

    @validator("Gender", pre=True)
    def readable_gender(cls, value: str) -> str:
        return str(value or "unknown")


def vendor_catalog() -> List[Dict[str, str]]:
    return [
        {
            "key": adapter.key,
            "display_name": adapter.display_name,
            "connection_type": adapter.connection_type,
            "auth_model": adapter.auth_model,
            "best_use": adapter.best_use,
            "sample_endpoint": adapter.sample_endpoint,
        }
        for adapter in VENDOR_ADAPTERS.values()
    ]


def normalize_vendor_patient(vendor: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    adapter = get_adapter(vendor)
    try:
        return adapter.mapper(payload)
    except ValidationError:
        raise
    except KeyError as exc:
        raise ValueError(f"{adapter.display_name} payload is missing {exc}") from exc


def generated_patient_payload(vendor: str) -> Dict[str, Any]:
    return get_adapter(vendor).generated_payload()


def source_name(vendor: str) -> str:
    return get_adapter(vendor).display_name


def get_adapter(vendor: str) -> VendorAdapter:
    key = vendor.strip().lower().replace("_", "-")
    aliases = {"veradigm": "allscripts", "athena": "athenahealth", "practicefusion": "practice-fusion"}
    key = aliases.get(key, key)
    if key not in VENDOR_ADAPTERS:
        supported = ", ".join(sorted(VENDOR_ADAPTERS))
        raise ValueError(f"Unsupported EHR vendor '{vendor}'. Supported vendors: {supported}")
    return VENDOR_ADAPTERS[key]


def _fhir_patient(payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload.get("resourceType") != "Patient":
        raise ValueError("Expected a FHIR Patient resource")
    return payload


def _athena_patient(payload: Dict[str, Any]) -> Dict[str, Any]:
    patient = AthenaPatientPayload(**payload)
    return {
        "resourceType": "Patient",
        "id": patient.patientid,
        "identifier": [{"system": "athenahealth", "value": patient.patientid}],
        "name": [{"family": patient.lastname, "given": [patient.firstname]}],
        "gender": patient.sex,
        "birthDate": patient.dob,
        "telecom": [{"system": "phone", "value": patient.mobilephone}],
        "address": [
            {
                "line": [patient.address1],
                "city": patient.city,
                "state": patient.state,
                "postalCode": patient.zip,
            }
        ],
    }


def _nextgen_patient(payload: Dict[str, Any]) -> Dict[str, Any]:
    patient = NextGenPatientPayload(**payload)
    phone = next((item.get("number", "") for item in patient.phones if item.get("type") in {"mobile", "home"}), "")
    return {
        "resourceType": "Patient",
        "id": patient.personId,
        "identifier": [{"system": "nextgen", "value": patient.medicalRecordNumber}],
        "name": [{"family": patient.lastName, "given": [patient.firstName]}],
        "gender": patient.gender,
        "birthDate": patient.dateOfBirth,
        "telecom": [{"system": "phone", "value": phone}],
        "address": [
            {
                "line": [patient.address.get("line1", "")],
                "city": patient.address.get("city", ""),
                "state": patient.address.get("state", ""),
                "postalCode": patient.address.get("postalCode", ""),
            }
        ],
    }


def _allscripts_patient(payload: Dict[str, Any]) -> Dict[str, Any]:
    patient = AllscriptsUnityPatientPayload(**payload)
    return {
        "resourceType": "Patient",
        "id": patient.ID,
        "identifier": [{"system": "allscripts-veradigm", "value": patient.MRN}],
        "name": [{"family": patient.LastName, "given": [patient.FirstName]}],
        "gender": patient.Gender,
        "birthDate": patient.DateOfBirth,
        "telecom": [{"system": "phone", "value": patient.Phone}],
        "address": [
            {
                "line": [patient.Address.get("Line1", "")],
                "city": patient.Address.get("City", ""),
                "state": patient.Address.get("State", ""),
                "postalCode": patient.Address.get("Zip", ""),
            }
        ],
    }


def _generated_fhir_patient(system: str) -> Dict[str, Any]:
    first, last = _person()
    patient_id = f"{system.upper()}-{random.randint(10000, 99999)}"
    return {
        "resourceType": "Patient",
        "id": patient_id,
        "identifier": [{"system": system, "value": patient_id}],
        "name": [{"family": last, "given": [first]}],
        "gender": random.choice(["female", "male"]),
        "birthDate": random.choice(["1987-01-17", "1992-04-03", "1979-05-03"]),
        "telecom": [{"system": "phone", "value": "555-0144"}],
        "address": [{"line": ["18 Clinic Way"], "city": "Boston", "state": "MA", "postalCode": "02114"}],
    }


def _generated_athena() -> Dict[str, Any]:
    first, last = _person()
    patient_id = f"ATH-{random.randint(10000, 99999)}"
    return {
        "patientid": patient_id,
        "firstname": first,
        "lastname": last,
        "dob": "1987-01-17",
        "sex": random.choice(["female", "male"]),
        "mobilephone": "555-0188",
        "address1": "41 Ambulatory Ave",
        "city": "Boston",
        "state": "MA",
        "zip": "02116",
    }


def _generated_nextgen() -> Dict[str, Any]:
    first, last = _person()
    patient_id = f"NG-{random.randint(10000, 99999)}"
    return {
        "personId": patient_id,
        "medicalRecordNumber": patient_id,
        "firstName": first,
        "lastName": last,
        "dateOfBirth": "1992-04-03",
        "gender": random.choice(["female", "male"]),
        "phones": [{"type": "mobile", "number": "555-0177"}],
        "address": {"line1": "27 Specialty Rd", "city": "Cambridge", "state": "MA", "postalCode": "02139"},
    }


def _generated_allscripts() -> Dict[str, Any]:
    first, last = _person()
    patient_id = f"AL-{random.randint(10000, 99999)}"
    return {
        "ID": patient_id,
        "MRN": patient_id,
        "FirstName": first,
        "LastName": last,
        "DateOfBirth": "1979-05-03",
        "Gender": random.choice(["female", "male"]),
        "Phone": "555-0166",
        "Address": {"Line1": "64 Provider St", "City": "Boston", "State": "MA", "Zip": "02115"},
    }


def _person() -> tuple[str, str]:
    return random.choice(["Mira", "Jordan", "Linh", "Ava", "Noah", "Sofia"]), random.choice(
        ["Patel", "Williams", "Nguyen", "Chen", "Garcia", "Singh"]
    )


VENDOR_ADAPTERS: Dict[str, VendorAdapter] = {
    "epic": VendorAdapter(
        key="epic",
        display_name="Epic",
        connection_type="FHIR R4 / SMART on FHIR",
        auth_model="OAuth 2.0, SMART launch, or backend services",
        best_use="Hospital and health-system patient, encounter, observation, and document exchange.",
        sample_endpoint="/api/ehr/epic/patient",
        mapper=_fhir_patient,
        generated_payload=lambda: _generated_fhir_patient("epic"),
    ),
    "athenahealth": VendorAdapter(
        key="athenahealth",
        display_name="athenahealth",
        connection_type="athenaOne REST plus FHIR APIs",
        auth_model="Developer portal credentials and OAuth-based API access",
        best_use="Ambulatory practice demographics, scheduling-adjacent workflows, and clinical exchange.",
        sample_endpoint="/api/ehr/athenahealth/patient",
        mapper=_athena_patient,
        generated_payload=_generated_athena,
    ),
    "nextgen": VendorAdapter(
        key="nextgen",
        display_name="NextGen",
        connection_type="FHIR R4 and vendor API payloads",
        auth_model="OAuth 2.0 against customer-specific endpoints",
        best_use="Specialty practice and ambulatory EHR/PM data exchange.",
        sample_endpoint="/api/ehr/nextgen/patient",
        mapper=_nextgen_patient,
        generated_payload=_generated_nextgen,
    ),
    "practice-fusion": VendorAdapter(
        key="practice-fusion",
        display_name="Practice Fusion",
        connection_type="FHIR API and partner APIs",
        auth_model="SMART on FHIR and registered developer access",
        best_use="Independent practice clinical data, CCDs, observations, and patient context.",
        sample_endpoint="/api/ehr/practice-fusion/patient",
        mapper=_fhir_patient,
        generated_payload=lambda: _generated_fhir_patient("practice-fusion"),
    ),
    "allscripts": VendorAdapter(
        key="allscripts",
        display_name="Allscripts / Veradigm",
        connection_type="Veradigm FHIR R4 and Unity-style APIs",
        auth_model="Veradigm developer access with OAuth-style authorization",
        best_use="Professional EHR, practice management, and clinical record integration.",
        sample_endpoint="/api/ehr/allscripts/patient",
        mapper=_allscripts_patient,
        generated_payload=_generated_allscripts,
    ),
}
