from __future__ import annotations

import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from healthcare.database import Database
from healthcare.seed import seed_starter_data
from healthcare.services import InteropService


ROOT = Path(__file__).parent
DB_PATH = ROOT / "healthcare_interop.db"
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8000"))


db = Database(DB_PATH)
service = InteropService(db)
seed_starter_data(service)


class HealthcareHandler(BaseHTTPRequestHandler):
    server_version = "HealthcareInterop/1.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        try:
            if path == "/":
                self._send_file(ROOT / "templates" / "index.html", "text/html")
            elif path == "/brief":
                self._send_file(ROOT / "templates" / "brief.html", "text/html")
            elif path.startswith("/static/"):
                self._send_file(ROOT / path.lstrip("/"))
            elif path == "/api/metrics":
                self._send_json(service.metrics())
            elif path == "/api/patients":
                self._send_json(service.search_patients(query.get("q", [""])[0]))
            elif path == "/api/messages":
                self._send_json(
                    service.recent_messages(
                        source=query.get("source", [""])[0],
                        status=query.get("status", [""])[0],
                    )
                )
            elif path == "/api/message":
                self._send_json(service.message_detail(query.get("id", [""])[0]))
            elif path == "/api/message-sources":
                self._send_json(service.message_sources())
            elif path == "/api/labs":
                self._send_json(service.lab_trends())
            elif path == "/api/quality":
                self._send_json(service.quality_report())
            elif path == "/api/pipeline":
                self._send_json(service.pipeline_health())
            elif path == "/api/exceptions":
                self._send_json(service.exception_queue())
            elif path == "/api/ehr/vendors":
                self._send_json(service.ehr_vendors())
            else:
                self._send_json({"error": "Route not found"}, status=404)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=400)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        payload = self._read_json_or_text()

        try:
            if parsed.path == "/api/rhapsody/hl7":
                message = payload.get("message", "") if isinstance(payload, dict) else str(payload)
                source = payload.get("source", "Rhapsody Route") if isinstance(payload, dict) else "Rhapsody Route"
                result = service.ingest_hl7(message, source=source)
                self._send_json(result, status=201)
            elif parsed.path == "/api/emr/fhir/Patient":
                result = service.ingest_fhir_patient(payload)
                self._send_json(result, status=201)
            elif parsed.path == "/api/workflows/rhapsody":
                result = service.generate_rhapsody_message()
                self._send_json(result, status=201)
            elif parsed.path == "/api/workflows/validation-check":
                result = service.generate_validation_failure()
                self._send_json(result, status=201)
            elif parsed.path.startswith("/api/ehr/") and parsed.path.endswith("/patient"):
                vendor = parsed.path.split("/")[3]
                if not isinstance(payload, dict):
                    raise ValueError("EHR patient payload must be JSON")
                result = service.ingest_ehr_patient(vendor, payload)
                self._send_json(result, status=201)
            elif parsed.path.startswith("/api/workflows/ehr/") and parsed.path.endswith("/patient"):
                vendor = parsed.path.split("/")[4]
                result = service.generate_ehr_patient(vendor)
                self._send_json(result, status=201)
            elif parsed.path.startswith("/api/exceptions/") and parsed.path.endswith("/resolve"):
                quarantine_id = int(parsed.path.split("/")[3])
                result = service.resolve_exception(quarantine_id)
                self._send_json(result)
            else:
                self._send_json({"error": "Route not found"}, status=404)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=400)

    def log_message(self, fmt: str, *args: object) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))

    def _read_json_or_text(self) -> object:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length else ""
        content_type = self.headers.get("Content-Type", "")
        if "application/json" in content_type:
            try:
                return json.loads(raw or "{}")
            except json.JSONDecodeError as exc:
                raise ValueError(f"Request body is not valid JSON: {exc.msg}") from exc
        return raw

    def _send_json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, indent=2, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str | None = None) -> None:
        if not path.exists() or not path.is_file():
            self._send_json({"error": "File not found"}, status=404)
            return
        body = path.read_bytes()
        guessed_type = content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", guessed_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), HealthcareHandler)
    print(f"EMR Interoperability Workbench running at http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
