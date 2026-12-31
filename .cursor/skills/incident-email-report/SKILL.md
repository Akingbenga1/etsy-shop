---
name: incident-email-report
description: >-
  Record a run problem and email medium or critical incidents to one or more
  recipients over SMTP. Use when a skill or workflow fails, stops, or needs a
  person to act, especially for critical problems.
---

# Incident Email Report

Record a problem from any skill or workflow and, when the severity is medium or critical, send one email report. Artifacts: [`incident-mail/`](../../../incident-mail/). Read [`incident-mail/AGENTS.md`](../../../incident-mail/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Incident with severity `medium` or `critical`, plus configured recipients and SMTP settings | One recorded report per incident identity | SMTP accepts every recipient and a receipt is saved as `accepted` |
| Incident with severity `low` | The incident is recorded and no email is sent | Receipt status `skipped` |
| Missing recipients or SMTP settings | No silent send | Named gap; no success receipt |
| The same incident identity already accepted or skipped | No second email | Existing receipt is reused |

## Severity

- `critical`: the run cannot safely continue, a paid or public write is in an unknown state, authorization is revoked, or an unattended run has stopped.
- `medium`: the run stopped on a missing credential, tool, approval, handoff, or provider failure that a person must resolve.
- `low`: progress is waiting on a normal choice or a scheduled result, and no immediate email is required.

## Workflow

1. Write an incident JSON file that satisfies [`contracts/incident-report.schema.json`](../../../contracts/incident-report.schema.json).
2. Use a stable `incident_id` for the same run, stage, and problem. Do not invent a new identity to send the same report again.
3. Keep secrets out of `summary`, `details`, and `action_needed`. The helper also redacts common secret assignments.
4. Check configuration without printing secrets:

```bash
python3 incident-mail/scripts/report_incident.py connection
```

5. Send or record the incident:

```bash
python3 incident-mail/scripts/report_incident.py send --incident <incident.json>
```

6. Treat the report as delivered only when the receipt status is `accepted` and `smtp_accepted` is true. A `skipped` receipt means the severity did not require email.

## Checklist

1. Classify severity from the run outcome.
2. Validate the incident contract.
3. Confirm recipients and SMTP settings are present before a medium or critical send.
4. Save the receipt and reuse it if the same incident is reported again.
5. Report success only from the receipt, not from the send command alone.
