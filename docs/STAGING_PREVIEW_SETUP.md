# NeuroLens Staging Preview

## Purpose

This branch is the isolated preview track for NeuroLens development. It is
based on the Phase 1 development branch and must remain separate from
`main` and the official Streamlit deployment.

- Development source: `neurolens-platform-phase1`
- Staging branch: `neurolens-staging-preview`
- Production branch: `main` (do not modify or merge automatically)

## Important deployment boundary

Creating this branch does **not** publish a public preview. A separate
Streamlit Community Cloud app must be created and explicitly connected to
this repository, this branch, and the correct entrypoint. That hosting action
requires the repository owner's Streamlit account access and confirmation.
No deployment token, account credential, or production secret belongs in
GitHub source code.

## Owner setup required for a public preview URL

1. Sign in to Streamlit Community Cloud using the account that owns the
   existing NeuroLens deployment.
2. Create a **new app**; do not edit or redeploy the existing official app.
3. Select repository `jaffrialina110-droid/neurolens`.
4. Select branch `neurolens-staging-preview`.
5. Select the intended entrypoint only after confirming it is safe for
   staging. The current app may use `app.py`; verify the repository file
   before selecting it.
6. Configure only staging-specific secrets. **Do not use the app's local
   SQLite file as durable account storage on Streamlit Community Cloud**:
   Streamlit's official docs state that local file storage is not guaranteed
   to persist and may be deleted. A separate external managed database is
   required for durable staging records. Never copy production credentials
   or production data into staging.
7. Deploy the new app and verify its URL, branch, commit, login, data
   isolation, and error logs.
8. Share the preview URL with the owner for acceptance testing.

## Release gate

No changes are published to the official website until all of the following
are true:

- Staging CI checks pass for the exact commit under review.
- The owner verifies the feature on the staging URL.
- Authentication, privacy, authorization, and data-isolation checks pass.
- A backup and rollback plan exists for any database migration.
- Staging uses external durable storage with a successful restart/redeploy
  test and isolated backup/restore test; Community Cloud local SQLite alone
  does not satisfy this requirement.
- The owner explicitly approves the release.
- Production deployment is performed as a separate, reviewed action.

## Feature reporting standard

Every release report must classify each feature as one of:

- **Implemented and tested** — code exists and automated tests pass.
- **Working in staging** — manually verified in the separate staging app.
- **Partial / limited** — some parts exist but full workflow is incomplete.
- **Not implemented** — planned only.
- **Blocked** — waiting on credentials, owner setup, external service, or
  unresolved security review.

Passing unit tests alone must never be described as a feature working in the
live app.

## Current status

- Staging branch created from the Phase 1 development head.
- Public Streamlit preview: **not deployed yet**.
- Existing official app: **unchanged**.
- Production database and secrets: **untouched**.
- No merge to `main` is authorized by this setup.


## Storage platform warning

The active legacy app currently stores accounts, journals, and Private Vault
records in local SQLite. The `NEUROLENS_DB_PATH` setting only selects a file
path; it does not make the file durable on Streamlit Community Cloud.

Streamlit's official documentation states that Community Cloud does not
guarantee local file storage persistence and may delete local SQLite data:
https://docs.streamlit.io/develop/concepts/connections/connecting-to-data

Therefore:
- Keep this preview restricted to synthetic/test data until external durable
  storage is designed and connected.
- Do not assume a restart/redeploy-safe SQLite volume exists on Community Cloud.
- Do not migrate to Supabase or another provider without a separately reviewed
  schema, encryption, access-control, migration, backup, and rollback plan.

## Database path variables are not interchangeable

The repository currently contains two separate SQLite code paths:

- The active legacy app in `app.py` reads the server-side
  `NEUROLENS_DB_PATH` setting and uses the legacy schema, including TEXT user
  IDs and encrypted Private Vault data.
- The separate Phase 1 foundation in `modules/storage.py` reads
  `NEUROLENS_DB` (default: `neurolens.sqlite3`) and uses its own schema,
  including INTEGER user IDs.

These settings point to different stores with different schemas. Do not copy
one variable into the other, point one module at the other's database, or
assume changing either setting migrates data or provides hosted durability.
A path setting selects a local file only.

The legacy app's `SUPABASE_KEY` configuration is also separate from
`modules/config.py`'s explicit `SUPABASE_ANON_KEY` setting. Do not copy
legacy Supabase credentials into staging. Review the credential's role and
permissions first; never place a service-role key in a client-facing or
untrusted runtime.
