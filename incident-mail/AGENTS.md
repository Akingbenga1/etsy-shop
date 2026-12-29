# AGENTS.md — incident email adapter

Adapter for reporting run problems by email. Domain-neutral incident rules stay in the skill and the shared contract. This folder owns SMTP delivery only.

## Layout

```
incident-mail/
├── AGENTS.md
├── .env.example
├── config/
│   └── recipients.example.json
└── scripts/
    └── report_incident.py
```

## Agent skill

Invoke **`incident-email-report`** when a run hits a problem that a person should see. Medium and critical incidents send email. Low incidents are recorded and not emailed.

## Credentials

SMTP settings come from secure environment variables or `incident-mail/.env.local`. Nonempty local values take precedence over the environment.

| Variable | Role |
|----------|------|
| `SMTP_HOST` | SMTP server host |
| `SMTP_PORT` | SMTP server port |
| `SMTP_USERNAME` | SMTP username |
| `SMTP_PASSWORD` | SMTP password |
| `SMTP_FROM` | Sender address |
| `SMTP_USE_TLS` | `true` to start TLS before login |
| `REPORT_RECIPIENTS` | One or more recipient addresses, separated by commas |

Recipients can also come from `incident-mail/config/recipients.local.json`. The environment or `.env.local` list wins when it is nonempty.

Never commit, log, or paste secrets. The current delivery account may be a Mailtrap SMTP inbox; another SMTP host uses the same variables.

## Verification

```bash
python3 incident-mail/scripts/report_incident.py connection
python3 incident-mail/scripts/report_incident.py send --incident <incident.json>
```

A send is successful only when the helper writes a receipt whose status is `accepted` or `skipped`, and `accepted` means the SMTP server accepted every recipient.
