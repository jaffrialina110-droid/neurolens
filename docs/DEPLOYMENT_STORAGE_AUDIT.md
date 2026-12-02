# NeuroLens deployment storage audit

**Status: staging storage configuration prepared; host persistence not verified.**

This review covers the active legacy Streamlit application on
`neurolens-staging-preview`. It does not certify production storage or change
the live deployment.

## What the repository confirms

- The active account, journal, and Private Vault code in `app.py` uses SQLite.
- Its default database path is `APP_DIR / "neurolens_data.db"`.
- The database and SQLite journal/WAL sidecar files are excluded from Git by
  `.gitignore`; GitHub commits are not a database backup.
- The current app's Supabase client initialization is not evidence that
  account, journal, or vault records are stored in Supabase. The reviewed
  account and data paths use local SQLite.
- `modules/storage.py` is a separate Phase 1 foundation with a different
  `neurolens.sqlite3` database and a different integer-ID schema. It is not
  wired into the active legacy app. Its plain-text journal schema must not be
  substituted for the encrypted legacy Private Vault.
- The repository does not identify the actual hosting provider or expose its
  mounted-volume configuration. Therefore restart retention, backups, and
  restore cannot be verified from source alone.

## Staging change

The active app now supports the server-side environment variable
`NEUROLENS_DB_PATH`.

- If set to an absolute path, the app uses that path for the active SQLite DB.
- If set to a relative path, it is resolved relative to the app directory.
- If unset, the existing development default remains
  `APP_DIR / "neurolens_data.db"`.
- The parent directory is created if needed, and SQLite connections use a
  30-second busy timeout.

This is a configuration hook only. It does not create persistent storage by
itself. The path must point to a host-managed persistent volume or durable
mounted filesystem. Do not point it at a temporary directory, container
scratch space, or a shared folder accessible to untrusted users.

## Required staging host verification

1. Identify the actual staging hosting provider and its documented persistent
   disk/volume feature. Confirm that the feature is available to this app and
   that its data survives redeploys, container replacement, and host restart.
2. Create a private, app-specific volume with restricted filesystem access.
   Mount it at a stable absolute path, for example
   `/var/lib/neurolens` (use the host's actual supported mount path).
3. Set the server-side environment variable
   `NEUROLENS_DB_PATH=/var/lib/neurolens/neurolens_data.db` (replace this
   example with the real mount path). Do not put database contents or secrets
   in Git, source files, or client-visible settings.
4. Deploy only to the staging environment with synthetic test accounts and
   synthetic journal/vault data. Confirm the runtime-reported database path
   is on the mounted volume without exposing the path to ordinary users.
5. Create a test account, a test journal entry, and a test vault. Verify
   encrypted journal data remains encrypted at rest. Restart/redeploy the
   staging app and verify the same account, journal entry, vault, and lockout
   state remain available.
6. Create a consistent SQLite backup using SQLite's online backup API or a
   host-coordinated stopped-app snapshot. Do not copy only the main database
   file while writes may be active; SQLite journal/WAL state may also matter.
7. Restore the backup into a separate isolated staging database path. Verify
   schema integrity, login, account isolation, encrypted journal decryption,
   vault unlock, and lockout behavior using test accounts.
8. Document backup frequency, retention, encryption, access control, restore
   owner, and a tested recovery-point/recovery-time objective before release.

## Release blockers

- Hosting provider and persistent-volume behavior not confirmed.
- Restart/redeploy persistence test not run on the actual host.
- Backup and isolated restore test not run.
- No production data migration or Supabase migration is authorized by this
  audit.
- Do not merge to `main`, deploy to production, or claim durable production
  storage until the above checks are completed and separately reviewed.

**Release decision: HOLD pending actual host verification and restore test.**
