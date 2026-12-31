"""Offline tests for incident email reporting."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "incident-mail" / "scripts"))

import report_incident
from shared.validation import validate_contract


class SmtpSink:
    def __init__(self):
        self.messages: list[bytes] = []
        self.recipients: list[str] = []
        self._sock = socket.socket()
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(5)
        self.port = self._sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass

    def _serve(self):
        while True:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket):
        with conn:
            reader = conn.makefile("rb")
            writer = conn.makefile("wb")

            def send(line: str):
                writer.write(line.encode("utf-8") + b"\r\n")
                writer.flush()

            send("220 localhost ESMTP")
            data_mode = False
            chunks: list[bytes] = []
            while True:
                raw = reader.readline()
                if not raw:
                    return
                if data_mode:
                    if raw == b".\r\n":
                        self.messages.append(b"".join(chunks))
                        data_mode = False
                        chunks = []
                        send("250 OK")
                    else:
                        chunks.append(raw)
                    continue
                line = raw.decode("utf-8", "replace").strip()
                command = line.split(" ", 1)[0].upper()
                if command in {"EHLO", "HELO"}:
                    send("250-localhost")
                    send("250 OK")
                elif command == "MAIL":
                    send("250 OK")
                elif command == "RCPT":
                    address = line.split(":", 1)[1].strip().strip("<>")
                    self.recipients.append(address)
                    send("250 OK")
                elif command == "DATA":
                    data_mode = True
                    send("354 End data with <CR><LF>.<CR><LF>")
                elif command == "QUIT":
                    send("221 Bye")
                    return
                else:
                    send("250 OK")


class IncidentMailTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.sink = SmtpSink()
        self.env = patch.dict(os.environ, {
            "AGENT_STATE_DIR": str(self.base / "state"),
            "SMTP_HOST": "127.0.0.1",
            "SMTP_PORT": str(self.sink.port),
            "SMTP_USERNAME": "",
            "SMTP_PASSWORD": "",
            "SMTP_FROM": "reports@example.com",
            "SMTP_USE_TLS": "false",
            "REPORT_RECIPIENTS": "owner@example.com,ops@example.com",
        }, clear=False)
        self.env.start()
        adapter = self.base / "adapter"
        adapter.mkdir()
        self.root = patch.object(report_incident, "ROOT", adapter)
        self.root.start()

    def tearDown(self):
        self.root.stop()
        self.env.stop()
        self.sink.close()
        self.temp.cleanup()

    def incident(self, **overrides):
        value = {
            "contract_version": "1.0",
            "incident_id": "run-1-generation-critical",
            "severity": "critical",
            "run_id": "run-1",
            "stage": "generation",
            "summary": "Generation stopped before a viewable video existed",
            "details": "password=super-secret token=abc123",
            "action_needed": "Check the generation job and resume the run",
            "occurred_at": "2030-01-01T00:00:00Z",
        }
        value.update(overrides)
        path = self.base / f"{value['incident_id']}.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_contract_accepts_medium_incident(self):
        validate_contract("incident-report", json.loads(self.incident(severity="medium").read_text()))

    def test_low_severity_is_recorded_without_email(self):
        result = report_incident.send(self.incident(severity="low", incident_id="run-1-low"))
        self.assertEqual(result["receipt"]["status"], "skipped")
        self.assertEqual(self.sink.messages, [])

    def test_medium_and_critical_send_to_every_recipient(self):
        for severity in ("medium", "critical"):
            with self.subTest(severity=severity):
                self.sink.messages.clear()
                self.sink.recipients.clear()
                result = report_incident.send(self.incident(severity=severity, incident_id=f"run-1-{severity}"))
                self.assertEqual(result["receipt"]["status"], "accepted")
                self.assertTrue(result["receipt"]["smtp_accepted"])
                self.assertEqual(result["receipt"]["recipients"], ["owner@example.com", "ops@example.com"])
                self.assertEqual(self.sink.recipients, ["owner@example.com", "ops@example.com"])
                body = self.sink.messages[0].decode("utf-8", "replace")
                self.assertIn(f"[{severity}]", body)
                self.assertNotIn("super-secret", body)
                self.assertNotIn("abc123", body)

    def test_duplicate_incident_does_not_send_again(self):
        path = self.incident()
        first = report_incident.send(path)
        second = report_incident.send(path)
        self.assertEqual(first["action"], "sent")
        self.assertEqual(second["action"], "reuse")
        self.assertEqual(len(self.sink.messages), 1)

    def test_missing_recipients_fail_closed(self):
        os.environ["REPORT_RECIPIENTS"] = ""
        with self.assertRaises(ValueError):
            report_incident.send(self.incident(incident_id="run-1-missing"))
        self.assertEqual(self.sink.messages, [])

    def test_connection_reports_missing_setup_without_secrets(self):
        os.environ["SMTP_PASSWORD"] = "super-secret"
        os.environ["REPORT_RECIPIENTS"] = ""
        os.environ["SMTP_HOST"] = ""
        result = report_incident.connection()
        self.assertFalse(result["smtp_configured"])
        self.assertIn("SMTP_HOST", result["missing"])
        self.assertIn("REPORT_RECIPIENTS", result["missing"])
        self.assertNotIn("super-secret", json.dumps(result))

    def test_cli_send_writes_accepted_receipt(self):
        incident = self.incident(incident_id="run-1-cli")
        completed = subprocess.run(
            [sys.executable, str(ROOT / "incident-mail" / "scripts" / "report_incident.py"), "send", "--incident", str(incident)],
            check=False,
            capture_output=True,
            text=True,
            env=os.environ.copy(),
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["receipt"]["status"], "accepted")
        self.assertTrue(Path(payload["receipt_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
