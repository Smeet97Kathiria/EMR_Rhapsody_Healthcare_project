from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class HL7Message:
    message_id: str
    message_type: str
    patient: dict[str, str] = field(default_factory=dict)
    encounter: dict[str, str] = field(default_factory=dict)
    labs: list[dict[str, str]] = field(default_factory=list)


def parse_hl7(raw: str) -> HL7Message:
    if not raw or "MSH|" not in raw:
        raise ValueError("Expected an HL7 v2 message beginning with MSH")

    normalized = raw.replace("\n", "\r")
    segments = [segment.split("|") for segment in normalized.split("\r") if segment.strip()]
    by_name = {segment[0]: segment for segment in segments}
    msh = by_name.get("MSH")

    if not msh or len(msh) < 10:
        raise ValueError("MSH segment is missing required message metadata")

    message_type = _field(msh, 8).replace("^", "_")
    message_id = _field(msh, 9)
    parsed = HL7Message(message_id=message_id, message_type=message_type)

    pid = by_name.get("PID")
    if pid:
        last_name, first_name = _split_name(_field(pid, 5))
        parsed.patient = {
            "patient_id": _component(_field(pid, 3), 0) or message_id,
            "mrn": _component(_field(pid, 3), 0),
            "first_name": first_name,
            "last_name": last_name,
            "birth_date": _date(_field(pid, 7)),
            "gender": _field(pid, 8),
            "address": _field(pid, 11).replace("^", " "),
            "phone": _field(pid, 13),
        }

    pv1 = by_name.get("PV1")
    if pv1:
        provider_last, provider_first = _split_name(_field(pv1, 7))
        parsed.encounter = {
            "encounter_id": _field(pv1, 19) or f"ENC-{message_id}",
            "patient_id": parsed.patient.get("patient_id", ""),
            "admit_type": _field(pv1, 2),
            "location": _field(pv1, 3).replace("^", "-"),
            "attending_provider": " ".join(part for part in [provider_first, provider_last] if part),
            "status": "active",
        }

    current_lab: dict[str, str] | None = None
    for segment in segments:
        if segment[0] == "OBR":
            current_lab = {
                "encounter_id": parsed.encounter.get("encounter_id", ""),
                "test_name": _component(_field(segment, 4), 1) or _field(segment, 4),
                "loinc_code": _component(_field(segment, 4), 0),
            }
        elif segment[0] == "OBX":
            lab = dict(current_lab or {})
            lab.update(
                {
                    "patient_id": parsed.patient.get("patient_id", ""),
                    "loinc_code": lab.get("loinc_code") or _component(_field(segment, 3), 0),
                    "test_name": lab.get("test_name") or _component(_field(segment, 3), 1),
                    "result_value": _field(segment, 5),
                    "units": _field(segment, 6),
                    "abnormal_flag": _field(segment, 8),
                }
            )
            parsed.labs.append(lab)

    return parsed


def _field(segment: list[str], index: int) -> str:
    return segment[index].strip() if len(segment) > index else ""


def _component(value: str, index: int) -> str:
    parts = value.split("^")
    return parts[index].strip() if len(parts) > index else ""


def _split_name(value: str) -> tuple[str, str]:
    parts = value.split("^")
    last = parts[0].strip() if parts else ""
    first = parts[1].strip() if len(parts) > 1 else ""
    return last, first


def _date(value: str) -> str:
    if len(value) == 8 and value.isdigit():
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    return value

