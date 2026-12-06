# Optional encrypted runtime: deployment and rollback

This is a preparation/runbook, not evidence of a deployment or a public reopening.
Keep `MAINTENANCE_MODE=1` throughout staging, restart and administrator/normal-user
acceptance. No bulk miniapp replacement is authorized.

## Deployment identity

Treat the following as one reviewed deployment unit:

- exact public source commit, consolidated version and `MINIAPP_RELEASE`;
- unchanged deployment `BOT_EPOCH` and verified historical package fingerprints;
- private repository, immutable `PRIVATE_RUNTIME_BLOB_SHA` (40 lowercase hex),
  and independent ciphertext `PRIVATE_RUNTIME_SHA256` (64 lowercase hex);
- `PRIVATE_RUNTIME_KEY` and `PRIVATE_RUNTIME_ACCOUNT_KEY`, provisioned as secrets;
- latest verified encrypted state snapshot, backup namespace and recovery key.

The fetcher refuses partial configuration, a public repository, redirects, a
bad blob identifier or a mismatched ciphertext hash. It retrieves the Git blob,
not a moving `contents/extensions/runtime.enc` path. Later backups therefore do
not replace the selected executable. Keep the private commit retaining the blob;
a hash alone cannot retrieve an object deleted or made inaccessible upstream.
The local loader additionally authenticates/decrypts the package and rejects
unsafe archive members. Neither fetch nor installation renews provider tokens.

The deployment artifact is distinct from the rolling encrypted research/state
bundle. Include only reviewed runtime dependencies, encrypted account seed and
compatibility archives, not research notes, tests or the public host candidate.
Do not place keys, plaintext credentials or decrypted runtime sources in the
public tree, CI logs, downloadable miniapps or source exports.

## Credential recovery gate

Persistent renewed credentials belong at
`CONFIG_DIR/private-runtime/account.enc` (0600, parent 0700). They use the
independent account key; the outer state archive is separately encrypted with
the state-backup passphrase. Preserve both layers' keys independently.

Recovery must use the newest verified snapshot with the current release-aware
backup tooling. Confirm account ciphertext is included even when media/blobs are
excluded. With restored persistent account state, a restart must not require the
seed account or a new SMS. A corrupt persisted account must fail, not silently
fall back to an older embedded seed. A wrong key must fail before provider I/O.
Offline synthetic tests prove these paths; they do not prove that a provider
will accept a future credential or that keys are recoverable after losing this
workspace. Preserve and verify a separately controlled recovery copy before
claiming disaster-recovery readiness. Repository secret-name inventory proves
presence only, not recoverability of secret values.

## Serialized rollout gate (next phase)

1. Freeze the candidate artifact and record blob SHA, ciphertext SHA256, size and
   private-repository verification; record source commit and current run.
2. Verify independent key custody and the latest state snapshot before changing
   production configuration. Do not rotate account or backup keys incidentally.
3. Keep maintenance closed and preserve serialized session concurrency. Provision
   both runtime secrets and both runtime pin variables together for the next
   reviewed code revision; do not dispatch an unreviewed old workflow to activate
   new credentials. No one-shot sender or bulk replacement may be armed.
4. Restore state first, stage the ciphertext, then start the runtime. Reject any
   staging or authentication error; do not bypass to plaintext credentials or
   another repository. Verify the latest credentials and restart persistence.
5. Run real admin and ordinary-user bot acceptance in maintenance scope, including
   Archivo/Enlace permissions, cancellation, deduplication, integrity and failure
   reporting. Offline fixtures do not substitute for this gate.
6. Reopen only after explicit authorization, never as a consequence of continuation.

## Rollback

- Keep the previous source SHA, workflow/configuration tuple, runtime blob/pin/key
  identity (or explicitly disabled runtime), and verified latest state snapshot.
- Stop/serialize the failing candidate, verify a final backup if possible, and use
  current release-aware tooling to recover the newest state into a separate path.
  Never overwrite the only good state or automatically choose stale credentials.
- Revert the reviewed source and its matching runtime tuple together, leaving
  maintenance active. To return to a runtime-disabled revision, clear both pins
  and both optional-runtime secrets only as a deliberate rollback operation.
- Do not switch to legacy Git backup recovery, remove replay fences, delete
  release assets/history, change the miniapp epoch, or resend uncertain deliveries.
- Prove rollback locally first. Real runner handover, live credential acceptance,
  off-host recovery and bot E2E remain separate operational checks.

Provider URLs and storage are revocable and finite. This preparation makes no
promise of indefinite retention or uninterrupted third-party availability.


## Explicit maintenance QA account

An owner-authorized ordinary test account can be named by the secret
`MAINTENANCE_TEST_ADDRESS` and a finite Unix timestamp `MAINTENANCE_TEST_UNTIL`.
The default is disabled. This is only an expiring exception to the maintenance
gate: the account must still complete directly verified SecureJoin and pass the
normal key-bound grant, ban, chat, instance, job and scope checks. It is never
added to administrator addresses. Other invitees remain denied; emergency
owner-only closure takes precedence. Remove the exception after the test window.
No miniapp controls or additional explanatory UI are introduced.
