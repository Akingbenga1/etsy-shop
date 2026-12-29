---
name: shop-orchestration
description: >-
  Coordinate directory-based agent skills through persistent, resumable runs.
  Use for end-to-end research, listing creation, media generation, and publishing,
  scheduled or unattended runs, approval policies, and resuming interrupted work.
---

# Shop Orchestration

The agent orchestrates this workspace by invoking skills. Each adapter remains independent, and agents pass validated contracts between skills. The shared commands below only store state and validate handoffs.

## Storage

Run commands from the repository root with Python 3.10 or later.

```bash
python3 shared/workflow.py storage
```

Storage resolution:

1. `AGENT_STATE_DIR`, an absolute path to a private persistent directory.
2. In a cloud environment with `/cursor/stores/user`, `/cursor/stores/user/agent-state/<project>`.
3. Otherwise, the gitignored `.agent-state/` directory in the repository, which is local to that checkout.

All agents participating in the same workflow must use the same storage. The storage must support atomic file replacement and operating-system file locks. Use a private directory outside Git for credentials and workflow state. Unattended runs must use persistent storage.

## Start or resume

1. Check storage. For a scheduled run, use `--unattended`.
2. Run `python3 shared/workflow.py run-list --open` and resume relevant unfinished work before creating more.
3. Choose a stable campaign key that identifies the requested work. Reuse that key across scheduled invocations and interruptions.

```bash
python3 shared/workflow.py run-start --workflow shop-orchestration --key <campaign-key> --input <input.json>
python3 shared/workflow.py run-show --run <run-id>
python3 shared/workflow.py artifact --run <run-id> --name research-brief.json
```

The input should identify the product or topic when one is known, and any requested starting stage. If no product idea is given, start research in discovery mode instead of waiting for a product. Store only non-secret data in run records. A different input requires a different campaign key.

Standalone skills also create a run when the caller has not supplied one.

## Stages

| Stage | Skill | Handoff |
|-------|-------|---------|
| `research` | `etsy-market-research` | Discovery or ready `research-brief.json`, validated against [`contracts/research-brief.schema.json`](../../../contracts/research-brief.schema.json) |
| `listing` | `etsy-listing-create` | `listing.json`, validated against [`contracts/shop-listing.schema.json`](../../../contracts/shop-listing.schema.json) |
| `generation` | `ugc-higgsfield-generate` | `media.json`, validated against [`contracts/publishable-media.schema.json`](../../../contracts/publishable-media.schema.json) |
| `publication` | `tiktok-ads-upload` | Publication receipt and confirmed final status |

Use `etsy-store-connect` when the run needs product details, images, or shop URLs. If the shop has no usable product, or the user gave no product idea, run research discovery and wait for a choice. After a product is chosen, create a shop listing with `etsy-listing-create` when that product is not already live in the shop. `etsy-listing-create` owns the listing image step: it uses an uploaded photo, or it collects appearance facts, writes the generation prompt, and generates the still. Do not start generation from a discovery brief, and do not promote a competitor listing as the shop product. A run may start at a later stage if the user supplies a valid ready handoff. Mark stages that were intentionally omitted as `skipped`.

For each stage:

1. Read the run record. Reuse a succeeded stage if its artifacts still exist and remain valid.
2. Mark the stage `active`.
3. Invoke the corresponding skill with the same run ID.
4. Validate its output and record the artifacts.

```bash
python3 shared/workflow.py stage --run <run-id> --stage research --status succeeded --artifact <absolute-path>
```

Stop at missing credentials, unavailable tools, required approvals, or an unchosen discovery shortlist, and mark the stage `waiting` or `failed` with a useful note. Preserve completed artifacts.

When a stage stops on a medium or critical problem, invoke **`incident-email-report`** with a stable incident identity for that run, stage, and problem. A normal wait for a user choice or a still-scheduled result is low severity and does not require email.

## External operations and duplicate prevention

Every paid generation, every listing creation, and every publication uses a durable operation record.

1. Create an identity JSON file and a content JSON file in the run's artifact directory.
2. Prepare the operation:

```bash
python3 shared/workflow.py prepare --run <run-id> --kind generation --identity <identity.json> --content <content.json> --cost <quoted-cost> --unit credits
```

3. Inspect the returned operation. If it already exists, resume or reuse it. Never change an identity merely to bypass an existing operation. Create a new identity only when the user explicitly requests a separate generation, listing, or publication.
4. Obtain the first interactive approval when it is still required, as described below.
5. Immediately before the external call, record the intent:

```bash
python3 shared/workflow.py begin --operation <operation-id> --content <content.json>
```

Only `submit_once` permits the call. Exit code `3` means the operation already started or finished; do not submit it again. The PostPulse publishing helper performs this step itself.

6. Save the provider's job or publication identifier immediately:

```bash
python3 shared/workflow.py update --operation <operation-id> --status submitted --data <result.json>
```

7. Update to `succeeded` only after verifying the observable result.

| State | Recovery |
|-------|----------|
| `prepared` | Obtain the first interactive approval if still required, then begin |
| `submitting` or `unknown` | Check the provider; do not submit again |
| `submitted` | Poll the recorded provider job |
| `draft` | Wait for the user or an authorized action on the existing draft |
| `succeeded` | Reuse the result |
| `failed` | Retry automatically after confirming no external effect occurred, unless a completed clip already exists |
| `rejected` | Report the provider failure; do not automatically repeat |
| `cancelled` | Stop |

If a provider confirms that a failed attempt had no effect, mark it `failed` with `--confirmed-no-effect --note <reason>`. Add `--release-cost` only if the provider also confirms there was no charge. Retry generation with `begin --retry` only when no completed clip exists for that requested generation, and do not ask for a new approval. If a UGC video already completed and is viewable, reuse that first video. A replacement retry is allowed only after a detailed explanation of why and explicit human approval. In an automated or unattended run, no replacement retry is allowed; hand the first video to publication immediately. Retry publication with the publishing helper's `--retry`. To revise failed content, use `prepare --revise-failed`.

Before the first operation after upgrading, inspect legacy files in each adapter's `output/` directory and check the relevant provider for matching existing work. If a legacy result matches, stop and reuse it rather than creating a duplicate.

## Approvals

The first paid generation, the first listing creation, and the first publication in an interactive run still need explicit user approval.

```bash
python3 shared/workflow.py approve --operation <operation-id> --content <content.json> --user-confirmed
```

After that approval, updated content and confirmed retries continue automatically. Prepare the new content, then submit it without asking again.

Unattended runs started with `--unattended` do not need a separate policy approval. They may create listings, generate, and publish automatically after the usual content, disclosure, and duplicate checks.

An optional policy can still set spending limits or allowed destinations:

```bash
python3 shared/workflow.py policy-set --file <policy.json>
python3 shared/workflow.py policy-show
```

Use [`contracts/automation-policy.example.json`](../../../contracts/automation-policy.example.json) as the template. Daily generation limits use UTC days and reserve the quoted cost before submission.

## Errors and retries

- Retry safe read requests on HTTP 408, 429, and 5xx, and on transient network errors.
- Use at most four attempts with exponential backoff and jitter; honor `Retry-After`.
- If the requested delay exceeds 60 seconds, pause the run and resume later.
- Do not blindly retry generation, listing creation, publication, uploads, or token rotation after a timeout or server error. Reconcile the outcome first.
- On invalid credentials or revoked authorization, pause and request reconnection.

## Scheduling and completion

When the user requests recurring execution, use the host agent's scheduling or automation capability to invoke this skill with the same persistent storage. Define the campaign key for each scheduled item so repeated triggers resume the same work. Do not create a schedule unless the user requests one.

At the beginning and end of every run, check outstanding publications. If a publication is scheduled for the future, mark its stage `waiting` and the run `waiting`; a later invocation checks it again.

```bash
python3 shared/workflow.py run-finish --run <run-id> --status completed
```

Finish a publishing run as `completed` only after the destination confirms publication. Report the run ID, completed artifacts, publication links, and any action needed from the user.
