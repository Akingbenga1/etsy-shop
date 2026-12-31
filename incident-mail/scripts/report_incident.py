#!/usr/bin/env python3
"""Record a run incident and email medium or critical reports over SMTP."""

from __future__ import annotations

import argparse
import json
import os
import re
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from shared.storage import file_lock, now, parse_dotenv, read_json, state_root, write_json
from shared.validation import validate_contract

SEND_SEVERITIES = {"medium", "critical"}
SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|bearer)\b\s*[:=]\s*\S+"
)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def load_settings() -> dict[str, str]:
    values = {
        "SMTP_HOST": os.environ.get("SMTP_HOST", ""),
        "SMTP_PORT": os.environ.get("SMTP_PORT", ""),
        "SMTP_USERNAME": os.environ.get("SMTP_USERNAME", ""),
        "SMTP_PASSWORD": os.environ.get("SMTP_PASSWORD", ""),
        "SMTP_FROM": os.environ.get("SMTP_FROM", ""),
        "SMTP_USE_TLS": os.environ.get("SMTP_USE_TLS", "true"),
        "REPORT_RECIPIENTS": os.environ.get("REPORT_RECIPIENTS", ""),
    }
    env_file = ROOT / ".env.local"
    if env_file.is_file():
        for key, value in parse_dotenv(env_file).items():
            if key in values and value:
                values[key] = value
    return values


def parse_recipients(raw: str) -> list[str]:
    recipients: list[str] = []
    for item in raw.split(","):
        address = item.strip()
        if not address:
            continue
        if not EMAIL_PATTERN.fullmatch(address):
            raise ValueError(f"Invalid recipient address: {address}")
        if address not in recipients:
            recipients.append(address)
    return recipients


def load_recipients(settings: dict[str, str]) -> list[str]:
    recipients = parse_recipients(settings.get("REPORT_RECIPIENTS", ""))
    if recipients:
        return recipients
    local = ROOT / "config" / "recipients.local.json"
    if local.is_file():
        data = read_json(local)
        if not isinstance(data, dict) or not isinstance(data.get("recipients"), list):
            raise ValueError("recipients.local.json must contain a recipients list.")
        return parse_recipients(",".join(str(item) for item in data["recipients"]))
    return []


def redact(text: str) -> str:
    return SECRET_PATTERN.sub(lambda match: f"{match.group(1)}=[redacted]", text)


def receipt_path(incident_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", incident_id).strip("-")
    if not safe:
        raise ValueError("Incident id is empty after sanitizing.")
    return state_root() / "incidents" / f"{safe}.json"


def build_message(incident: dict[str, Any], sender: str, recipients: list[str]) -> EmailMessage:
    message = EmailMessage()
    severity = incident["severity"]
    message["Subject"] = f"[{severity}] {redact(incident['summary'])}"
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    lines = [
        f"Severity: {severity}",
        f"Incident: {incident['incident_id']}",
        f"Occurred: {incident['occurred_at']}",
        f"Summary: {redact(incident['summary'])}",
    ]
    if incident.get("run_id"):
        lines.append(f"Run: {incident['run_id']}")
    if incident.get("stage"):
        lines.append(f"Stage: {incident['stage']}")
    if incident.get("details"):
        lines.extend(["", "Details:", redact(incident["details"])])
    if incident.get("action_needed"):
        lines.extend(["", "Action needed:", redact(incident["action_needed"])])
    message.set_content("\n".join(lines) + "\n")
    return message


def deliver(settings: dict[str, str], message: EmailMessage, recipients: list[str]) -> None:
    host = settings["SMTP_HOST"].strip()
    port_text = settings["SMTP_PORT"].strip()
    sender = settings["SMTP_FROM"].strip()
    if not host or not port_text or not sender:
        raise ValueError("SMTP_HOST, SMTP_PORT, and SMTP_FROM are required to send email.")
    port = int(port_text)
    use_tls = settings.get("SMTP_USE_TLS", "true").strip().lower() not in {"0", "false", "no"}
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        if use_tls:
            smtp.starttls()
            smtp.ehlo()
        username = settings["SMTP_USERNAME"].strip()
        if username:
            smtp.login(username, settings["SMTP_PASSWORD"])
        refused = smtp.send_message(message, from_addr=sender, to_addrs=recipients)
    if refused:
        raise RuntimeError("SMTP refused one or more recipients.")


def connection() -> dict[str, Any]:
    settings = load_settings()
    recipients = load_recipients(settings)
    missing = [key for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_FROM") if not settings[key].strip()]
    if not recipients:
        missing.append("REPORT_RECIPIENTS")
    return {
        "smtp_configured": not missing,
        "missing": missing,
        "recipient_count": len(recipients),
        "tls": settings.get("SMTP_USE_TLS", "true"),
    }


def send(incident_file: Path) -> dict[str, Any]:
    incident = read_json(incident_file)
    validate_contract("incident-report", incident)
    path = receipt_path(incident["incident_id"])
    with file_lock(state_root() / "locks" / f"incident-{path.stem}.lock"):
        if path.is_file():
            existing = read_json(path)
            if existing.get("status") in {"accepted", "skipped"}:
                return {"action": "reuse", "receipt_path": str(path), "receipt": existing}

        receipt = {
            "contract_version": "1.0",
            "incident_id": incident["incident_id"],
            "severity": incident["severity"],
            "recipients": [],
            "delivery": "smtp",
            "status": "skipped",
            "smtp_accepted": False,
            "checked_at": now(),
        }
        if incident["severity"] not in SEND_SEVERITIES:
            write_json(path, receipt)
            return {"action": "skipped", "receipt_path": str(path), "receipt": receipt}

        settings = load_settings()
        recipients = load_recipients(settings)
        if not recipients:
            raise ValueError("At least one report recipient is required.")
        sender = settings["SMTP_FROM"].strip()
        message = build_message(incident, sender, recipients)
        deliver(settings, message, recipients)
        receipt.update({
            "recipients": recipients,
            "status": "accepted",
            "smtp_accepted": True,
            "checked_at": now(),
        })
        write_json(path, receipt)
        return {"action": "sent", "receipt_path": str(path), "receipt": receipt}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("connection")
    send_parser = sub.add_parser("send")
    send_parser.add_argument("--incident", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "connection":
            result = connection()
        else:
            result = send(args.incident)
        print(json.dumps(result, indent=2))
        return 0
    except (RuntimeError, ValueError, OSError, smtplib.SMTPException) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
