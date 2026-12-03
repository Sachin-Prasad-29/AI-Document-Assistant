# Incident Response Runbook

Applies to production incidents affecting Acme Corp services.

## Severity levels

- **SEV1 — Critical**: complete outage or data-loss risk. Acknowledge within **15 minutes**. Page the Incident Commander immediately; **VP Engineering and CTO** are notified automatically.
- **SEV2 — Major**: significant degradation or partial outage. Acknowledge within **30 minutes**.
- **SEV3 — Minor**: minor bug with a workaround. Handled on the next business day; no paging.
- **SEV4 — Cosmetic**: triaged into the backlog.

## Communication cadence

- SEV1: status update every **30 minutes** on the status page and in the incident channel.
- SEV2: status update every **60 minutes**.
- SEV1/SEV2: the first status-page post must appear within **20 minutes** of declaration.

## Escalation

- If an on-call page is unacknowledged for **30 minutes**, it escalates to the secondary on-call and then to the Engineering Manager.

## During the incident

- Open an incident channel named `#inc-YYYY-MM-DD-shortdesc`.
- Assign one Incident Commander (mitigation) and one Scribe (timeline).
- Verbal comms only until the timeline is captured; no side debates in DMs.

## Post-incident

- Blameless postmortem document due within **5 business days** for SEV1 and SEV2.
- Action items are tracked in the incident tracker and must be closed within **2 weeks**.
- Postmortems are shared company-wide; names are never attached to causes.

## On-call rotation

- On-call rotates weekly. Swaps are arranged via the on-call tool; do not trade pages informally.
