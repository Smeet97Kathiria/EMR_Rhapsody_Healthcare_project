# EMR Interoperability Workbench

A Python healthcare interoperability application that models how EMR data moves through vendor adapters and a Rhapsody-style HL7 route, passes Pydantic validation, lands in a normalized data store, and becomes visible through an operational dashboard.

## System Capabilities

The application provides a focused implementation of common healthcare interface workflows:

- EMR interoperability concepts: HL7 v2, FHIR-style JSON, ADT and ORU events.
- Integration engine workflow: Rhapsody-like inbound routes, message tracking, acknowledgements, and validation.
- Data engineering fundamentals: ingestion, normalization, persistence, quality scoring, exception handling, and analytics-ready tables.
- Healthcare operations view: patient lookup, message status, pipeline health, lab signals, exception queue, and data quality.
- Python backend implementation: HTTP routes, Pydantic schemas, SQLite, tests, and a clear project structure.
- Multi-EHR adapter design: Epic, athenahealth, NextGen, Practice Fusion, and Allscripts/Veradigm payloads normalize into one validated pipeline.

> The application does not require access to a live EMR or Rhapsody tenant. The integration boundaries are designed so the included adapters can be replaced with authenticated vendor API clients or interface-engine routes.

## Run the app

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open:

```text
http://127.0.0.1:8000
```

The app creates `healthcare_interop.db` automatically and loads a starter set of patient, encounter, and lab messages so the operational dashboard has meaningful data on first launch.

## What the system does

The project implements a realistic interface-monitoring use case:

1. A Rhapsody route or EHR-facing service sends HL7 v2, FHIR, or vendor-shaped patient data into the app.
2. The app parses the message and validates the normalized patient, encounter, and lab records with Pydantic.
3. Clean records are written to SQLite tables that are ready for reporting or downstream ETL.
4. Rejected messages are written to message history, and active validation failures are placed in an exception queue with a correlation ID and a human-readable reason.
5. The dashboard separates active exceptions from historical rejected messages, while also showing message flow, data quality, pipeline runs, lab signals, and patient lookup.

## EHR connectors included

The app includes adapters for common EHR integration patterns:

- Epic: FHIR R4 / SMART on FHIR-style Patient resources.
- athenahealth: athenaOne-style REST patient payloads normalized to FHIR.
- NextGen: vendor patient payloads normalized to FHIR.
- Practice Fusion: FHIR Patient resources.
- Allscripts / Veradigm: Unity-style patient payloads normalized to FHIR.

These adapters are credential-free for this implementation. In a real deployment, the same adapter boundary would hold OAuth configuration, token handling, customer-specific base URLs, retry rules, and vendor-specific field mapping.

## API examples

### Send an HL7 message the way a Rhapsody route might forward it

```bash
curl -X POST http://127.0.0.1:8000/api/rhapsody/hl7 \
  -H "Content-Type: application/json" \
  -d '{"source":"Rhapsody Intake Route","message":"MSH|^~\\&|EPIC|HOSP|RHAPSODY|INT|202605250830||ADT^A01|MSG90001|P|2.5\rPID|1||P90001^^^MRN||Patel^Mira||19870117|F|||100 Main St^^Boston^MA^02115||555-123-8888\rPV1|1|I|5E^512^A|EL|||NPI1234^Chen^Ava|||||||||||V90001\r"}'
```

### Send a FHIR Patient resource from an EMR-facing service

```bash
curl -X POST http://127.0.0.1:8000/api/emr/fhir/Patient \
  -H "Content-Type: application/json" \
  -d '{"resourceType":"Patient","id":"P90002","name":[{"family":"Nguyen","given":["Linh"]}],"gender":"female","birthDate":"1992-04-03","telecom":[{"system":"phone","value":"555-0102"}]}'
```

### Generate a patient payload through a specific EHR adapter

```bash
curl -X POST http://127.0.0.1:8000/api/workflows/ehr/epic/patient
curl -X POST http://127.0.0.1:8000/api/workflows/ehr/athenahealth/patient
curl -X POST http://127.0.0.1:8000/api/workflows/ehr/nextgen/patient
curl -X POST http://127.0.0.1:8000/api/workflows/ehr/practice-fusion/patient
curl -X POST http://127.0.0.1:8000/api/workflows/ehr/allscripts/patient
```

## Project layout

```text
app.py                  # HTTP server and API routes
healthcare/
  database.py           # SQLite schema and repository functions
  ehr_adapters.py       # Epic, athenahealth, NextGen, Practice Fusion, and Allscripts adapters
  hl7.py                # HL7 v2 parser for ADT/ORU-style messages
  quality.py            # Healthcare data quality checks
  schemas.py            # Pydantic contracts for validated clinical records
  seed.py               # Starter EMR and Rhapsody messages
  services.py           # Ingestion, validation, and dashboard logic
static/
  app.css               # Dashboard styling
  app.js                # Browser-side dashboard behavior
templates/
  index.html            # Front-facing dashboard
tests/
  test_ehr_adapters.py
  test_hl7.py
  test_quality.py
  test_schemas.py
  test_services.py
```

## Run tests

```bash
.venv/bin/python -m unittest discover -s tests
```

## Deploy on Render

The repository includes `render.yaml` for a Render Web Service.

- Build command: `pip install -r requirements.txt`
- Start command: `python app.py`
- Runtime: Python `3.11.11`

The server reads Render's `PORT` environment variable and binds to `0.0.0.0`, which is required for public web service traffic.

## Author

Smeet Kathiria

## License

This project is available under the MIT License. See [LICENSE](LICENSE) for details.

## Real integration path

For a production version, the next step would be to connect these boundaries to real systems:

- Rhapsody route output calling `/api/rhapsody/hl7` or `/api/rhapsody/fhir`.
- EMR FHIR bulk export or polling job writing to the same service layer.
- A production database such as PostgreSQL.
- Authentication, audit logging, PHI controls, TLS, and role-based access.
- Observability with structured logs, alert thresholds, and a ticketing workflow for active validation exceptions.
