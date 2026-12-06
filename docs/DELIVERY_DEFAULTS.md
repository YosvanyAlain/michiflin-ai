# Delivery policy

Default attachment payloads are 10 MiB for exact `@nauta.cu` mailboxes and 100 MiB for other destinations. These are defaults, not claims that every provider accepts that size. The domain rule is independent of any UI mode. Existing personal preferences are preserved; new/reset preferences use the domain default. The `/parte` or `/part` command remains available (1–100 MiB).

Verified per-mailbox profiles always impose their stricter ceilings. MIME encoding increases message size beyond the attachment payload. Explicit permanent size rejections may downshift the part size only before any part has been delivered. Ambiguous delivery and partial delivery are held for review to avoid duplicates.

Public maintenance stays enabled while the owner validates the candidate. Maintenance, access revocation, per-job holds, queue controls and shared capacity protection remain independent.
