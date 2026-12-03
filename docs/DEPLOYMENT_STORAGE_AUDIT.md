# NeuroLens deployment storage audit

**Status: SQLite path configuration prepared; Streamlit Community Cloud persistence is not guaranteed. External durable storage is required before real-user use.**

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
- `docs/STAGING_PREVIEW_SETUP.md` identifies Streamlit Community Cloud as the
  intended preview host, but no separate staging app has been deployed or
  manually verified. Streamlit's official documentation explicitly says
  Community Cloud does not guarantee persistence of local file storage and
  may delete local SQLite data. The platform's documented local-SQLite
  example is described as semi-persistent only.
- No external managed database, object store, backup service, or mounted
  durable volume is configured for the active legacy account database.
  Therefore a path variable alone cannot make Community Cloud SQLite durable.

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
itself. In particular, do not assume it makes SQLite durable on Streamlit
Community Cloud: the official platform documentation says local file storage
is not guaranteed to persist and may be deleted. A stable mount path is useful
only on a hosting platform that explicitly supports a durable volume. For
Community Cloud, the app needs an external managed database/storage design
before any real-user records are accepted.

## Disposable SQLite backup utility

A guarded helper is available at `scripts/backup_sqlite.py`. It uses
SQLite's online backup API rather than copying the live database file, opens
the supplied source in read-only mode, validates the backup with
`PRAGMA integrity_check` and `PRAGMA foreign_key_check`, and publishes the
completed file atomically with a same-directory hard link. This publication
fails rather than replacing a destination created concurrently by another
process. It refuses identical source/destination paths, missing sources,
missing destination directories, and existing destinations.

Example (run only after making a protected disposable copy of the database):

```bash
python scripts/backup_sqlite.py /path/to/disposable-copy.sqlite3 /path/to/new-backup.sqlite3
```

The utility does not encrypt the backup, upload it off-site, configure
retention, or make a hosting volume durable. Protect the destination with
appropriate filesystem permissions and encryption, and do not commit backups
to Git. Synthetic fixture tests cover backup validation and a backup-to-isolated-database
restore round trip, including preservation of a synthetic encrypted-content
blob, generated columns, indexes, views, triggers, and SQLite migration markers.
A schema-audit comparison also checks that source, backup, and isolated restore
reports match apart from their filenames. This verifies the utility workflow
only; it has **not** been run against any actual NeuroLens database or real
deployment backup.

## External database migration plan

The source-level architecture, table inventory, identity mapping, schema mismatches, Private Vault safeguards, RLS requirements, staged rollout, and test gates are documented in [SUPABASE_MIGRATION_ARCHITECTURE.md](SUPABASE_MIGRATION_ARCHITECTURE.md). This is a design only; no remote project or migration has been applied.

## Required staging storage decision and verification

1. Treat Streamlit Community Cloud local SQLite as non-durable. Its official
   documentation says local file storage is not guaranteed to persist and
   may be deleted. Do not use `NEUROLENS_DB_PATH` to imply otherwise.
2. Select an external managed database/storage service for staging and
   production separately. Define schema compatibility, account identity,
   encryption/key handling for the Private Vault, connection security,
   access controls, and migration/rollback before changing active data paths.
3. Configure only staging credentials in the staging secret manager. Never
   put database contents, passwords, tokens, or service-role keys in Git,
   source files, screenshots, or chat.
4. Use synthetic test accounts and synthetic journal/vault data. Verify
   encrypted journal data remains encrypted at rest and account isolation
   holds across all read/write paths.
5. Restart/redeploy the staging app and verify the same synthetic accounts,
   journal entries, vault records, and lockout state remain available.
6. Create a consistent backup using the selected database provider's
   supported backup/export mechanism. If SQLite is used on a host that truly
   supports durable volumes, use SQLite's online backup API or a
   host-coordinated stopped-app snapshot; do not copy only the main DB file
   while writes may be active.
7. Restore the backup into a separate isolated staging database. Verify
   schema integrity, login, account isolation, encrypted journal decryption,
   vault unlock, and lockout behavior using synthetic accounts.
8. Document backup frequency, retention, encryption, access control, restore
   owner, and tested recovery-point/recovery-time objectives before release.

## Platform evidence

- Streamlit's data-connection documentation states that Community Cloud does
  not guarantee persistence of local file storage and may delete SQLite data:
  https://docs.streamlit.io/develop/concepts/connections/connecting-to-data
- Streamlit's static-file documentation likewise says files generated while
  an app runs are not guaranteed to persist across user sessions:
  https://docs.streamlit.io/develop/concepts/configuration/serving-static-files

These platform statements are why external durable storage is a release gate.

## Release blockers

- External durable storage provider not selected or integrated.
- Restart/redeploy persistence test not run on an actual staging deployment.
- Backup and isolated restore test not run.
- No production data migration or Supabase migration is authorized by this
  audit. Existing Supabase client initialization is not an active database
  migration.
- Do not merge to `main`, deploy to production, or claim durable production
  storage until the above checks are completed and separately reviewed.

**Release decision: HOLD pending actual host verification and restore test.**
