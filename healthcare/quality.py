from __future__ import annotations


REQUIRED_PATIENT_FIELDS = ("patient_id", "mrn", "first_name", "last_name", "birth_date", "gender")


def patient_quality(patient: dict[str, str]) -> dict[str, object]:
    missing = [field for field in REQUIRED_PATIENT_FIELDS if not patient.get(field)]
    score = max(0, 100 - len(missing) * 15)
    warnings: list[str] = []

    birth_date = patient.get("birth_date", "")
    if birth_date and len(birth_date) != 10:
        warnings.append("Birth date is not normalized to YYYY-MM-DD")
        score -= 10

    gender = patient.get("gender", "")
    if gender and gender not in {"F", "M", "O", "U", "female", "male", "other", "unknown"}:
        warnings.append("Gender value does not match expected EMR/FHIR conventions")
        score -= 5

    errors = [f"Missing {field}" for field in missing] + warnings
    return {"score": max(0, score), "errors": errors}

