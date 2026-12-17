# Personal eBook Metadata Privacy Audit

**Status:** Audit and migration design only — no schema or user-data migration has been applied.
**Branch:** `neurolens-staging-preview`
**Scope:** `ebook_chapters` metadata at rest and the existing encrypted chapter body.

## Finding

The current `ebook_chapters` table stores:

- `chapter_title` as plaintext (`TEXT NOT NULL`)
- `category` as plaintext (`TEXT DEFAULT 'Personal Writing'`)
- `encrypted_content` as encrypted text

The save path in `app.py` obtains the unlocked private-vault master key from the Streamlit session and calls `encrypt_private_data(content, master_key)` for the chapter body. It inserts the title and category directly into their plaintext columns. The load path scopes rows by the current `user_id`, decrypts the body, and returns the title and category directly from those columns.

This means the body is protected at rest by the existing application encryption flow, but chapter titles and categories are visible to anyone who can read the SQLite database file or a raw database backup. User-scoped SQL queries are useful application-level isolation; they do not encrypt metadata inside the database file.

## Other relevant exposure

- The eBook PDF is deliberately exported as a readable document. A downloaded PDF is not encrypted by this feature.
- The PDF creator display name is read from the account profile and placed in the PDF.
- The full-book export title is supplied at export time; it is not part of the chapter-row schema shown in this audit.
- This audit did not inspect a production database, backups, host filesystem permissions, or real user records.

## Recommended backward-compatible migration

Do not immediately rename/drop the current columns or rewrite existing rows at application startup. Existing chapters must remain readable if a user has not yet unlocked their private vault.

### Phase A — additive schema

1. Add nullable columns such as `encrypted_title` and `encrypted_category` using an additive migration.
2. Keep the old columns temporarily so older application versions and not-yet-migrated rows remain readable.
3. Do not put the private master key, decrypted metadata, or plaintext metadata into logs, analytics, error messages, or owner/staff dashboards.

### Phase B — new writes

1. Require the existing authenticated account and active private-vault session, as the current save path does.
2. Encrypt title and category with the same per-user private master key and established `encrypt_private_data` primitive used for the body.
3. Write encrypted metadata and encrypted body in one database transaction.
4. For newly written rows, avoid storing user-supplied title/category in the legacy plaintext columns. A schema transition must first resolve the current NOT NULL title constraint; do not insert fake display metadata that could leak or confuse old code.

### Phase C — per-user migration on unlock

1. Migrate only the authenticated user's rows after their private vault has been successfully unlocked.
2. For each row, encrypt the legacy title/category with that user's unlocked master key and update the encrypted columns in a transaction.
3. Make the operation idempotent: rows already carrying valid encrypted metadata are skipped.
4. Preserve row IDs, `user_id`, body ciphertext, and timestamps unless a specific migration requirement demands a change.
5. If any row fails, roll back that user's migration batch and keep the old application behavior available. Do not silently replace unreadable metadata with blank values.
6. Never attempt to migrate all users at once at startup: the server does not have every user's private master key.

### Phase D — dual-read and verification

1. Prefer decrypting encrypted metadata when present.
2. Use legacy plaintext columns only for rows not yet migrated, and only after the correct account and private vault have been verified.
3. Add tests for two-user isolation, missing/wrong keys, corrupted ciphertext, partial migration, repeat migration, transaction rollback, legacy-row compatibility, and encrypted-only new writes.
4. Verify export still receives decrypted metadata only after the current private-session checks pass.

### Phase E — retirement of plaintext metadata

1. Measure migration coverage without recording metadata values.
2. Keep a documented rollback window and a tested backup/restore procedure.
3. Only after all supported users' rows have been migrated and compatibility is proven, plan a separate migration to remove legacy plaintext columns.
4. Do not drop old columns as part of the first additive migration.

## Security and product decisions still required

- Confirm whether category is sensitive enough to encrypt; recommended default is to encrypt both title and category consistently.
- Confirm the key lifecycle and recovery behavior for existing vaults. Metadata must use the same user's vault key; a global application key is not an acceptable substitute.
- Define how legacy rows are handled if a user never unlocks again. Their existing plaintext metadata remains exposed until migrated.
- Decide whether PDF exports should offer optional password protection. Until then, clearly warn users that downloaded PDFs are readable files.
- Review account display names and any other metadata separately; encrypting the chapter title/category alone does not hide the user's identity or timestamps.

## Acceptance criteria before production use

- New rows store no user-provided title/category in plaintext.
- Existing rows are migrated only with the owning user's unlocked key.
- Migration is atomic, repeatable, user-scoped, and recoverable.
- A wrong key or corrupt ciphertext fails closed without destroying legacy data.
- No private eBook metadata is exposed in logs, staff tools, or owner dashboards by default.
- Tests cover legacy compatibility and two-account isolation.
- Backup and restore have been verified on a disposable copy before any real database migration.

## Current disposition

This commit records the finding and a safe migration plan only. It does **not** claim that eBook metadata is encrypted today, does not change the live app, and does not modify any database or user data.


## Isolated implementation added on staging

The staging branch now contains `modules/ebook_metadata.py`, a small helper layer that accepts the existing per-user encryption/decryption functions as injected callables. It encrypts both title and category and fails closed if ciphertext is missing or decryption fails. Unit tests are in `tests/test_ebook_metadata.py`, and the staging CI workflow compiles and runs these tests.

**Important limitation:** this helper is not wired into `app.py` or the SQLite schema. It does not perform database migration, does not change current writes or reads, and does not make existing plaintext metadata private. Integration remains a separate task requiring additive schema changes, transactional per-user migration after vault unlock, dual-read compatibility, and verified rollback.


## Isolated transactional migration helper added on staging

The staging branch now also contains `modules/ebook_metadata_migration.py` and `tests/test_ebook_metadata_migration.py`. The helper:

- Adds nullable encrypted metadata columns inside a SQLite savepoint when they are absent.
- Migrates only the supplied account's rows using a caller-supplied encryption function (the intended caller must supply the already-unlocked owner's existing vault key).
- Writes both ciphertext values before clearing legacy plaintext title/category fields.
- Rejects partial ciphertext and invalid legacy titles rather than overwriting or guessing.
- Rolls back schema and data changes together on failure, and is idempotent on repeated calls.

The synthetic in-memory SQLite tests cover per-user isolation, successful migration, repeat calls, partial ciphertext, empty legacy title, and rollback after an encryption failure.

**Integration status remains unchanged:** this migration helper is not called by `app.py`, no production or staging database has been migrated, and current app reads/writes still use the existing schema. The tests validate the isolated helper only; app-level unlock sequencing, dual-read, new-write behavior, export compatibility, and rollback against a disposable copy remain to be implemented and verified before integration.


## Staging application integration update

The staging `app.py` now wires the migration helper into the eBook save/load paths:

- The eBook schema for newly created databases includes nullable `encrypted_title` and `encrypted_category` columns. Existing databases receive those columns additively when the eBook feature is used after vault unlock.
- `save_ebook_chapter` validates the account-bound unlocked vault session, encrypts title, category, and body with the existing private master key, then migrates that user's legacy rows and inserts the new chapter in the same SQLite transaction. New rows store empty strings in the legacy `NOT NULL` title field and legacy category field, with metadata only in ciphertext columns.
- `load_ebook_chapters` runs the idempotent per-user migration only after the vault session is validated. It decrypts encrypted metadata when present and supports legacy plaintext metadata only for rows without ciphertext, within the authenticated owner's unlocked session.
- Partial or corrupt encrypted metadata fails closed; it is not used as a reason to fall back to plaintext. A failed migration rolls back and leaves valid legacy rows available through the compatibility read path.
- PDF export continues to receive the decrypted chapter objects only after the eBook load path has validated the unlocked vault session.

The CI test suite now also checks that encrypted-only rows can be inserted while preserving compatibility with the old schema's `chapter_title TEXT NOT NULL` constraint.


## Verified cleanup of leftover legacy metadata

The repository load path now handles a legacy edge case where both ciphertext
columns are already populated but plaintext title/category copies remain:

- The migration helper still does not erase those copies because it has no
  access to the owner's decryptor and cannot validate ciphertext.
- After the authenticated repository load successfully decrypts both metadata
  fields with the supplied owner's decryptor, it clears the leftover plaintext
  columns for that account-scoped row in a database transaction.
- If metadata decryption fails, the row is skipped and its plaintext values
  remain untouched for recovery. Database write failures roll back the load
  transaction and return a repository error.

Regression tests cover both successful verified cleanup and preservation of
plaintext when ciphertext is corrupt. This is still synthetic SQLite/CI
coverage; it does not verify a hosted database or a real vault session.

**Verification boundary:** this is staging code, not a migration of any actual app database. CI validates syntax and isolated helper/SQLite behavior; it does not import the full Streamlit app or exercise a real account/vault session. A disposable-copy end-to-end check and review of the hosting database path are still required before production use. No live database was accessed or modified.


## Testable repository integration on staging

The staging app now delegates its eBook SQLite operations to
`modules/ebook_repository.py`. The Streamlit layer remains responsible for
login and unlocked-vault checks, and injects the current account's encryption
and decryption functions. The repository layer provides schema initialization,
transactional save, per-user migration and load, and account-scoped deletion.

New disposable in-memory SQLite integration tests in
`tests/test_ebook_repository.py` exercise the repository against the legacy
`chapter_title TEXT NOT NULL` schema. They cover owner-only migration, encrypted
new writes, decrypted reads, repeated-load idempotence, wrong-key fail-closed
behavior, account-scoped deletion, and fresh-schema initialization. The schema
initializer retains the user foreign-key constraint.

**Verification boundary:** these tests do not import Streamlit or authenticate
against a real user account. The tests use injected deterministic test
encryptors, not production vault keys. They do not validate hosting persistence,
real vault unlock/session behavior, or actual PDF download delivery. No real
database has been opened or migrated, and no live deployment or `main` branch
has been changed.


## PDF export resource bounds and metadata

The staging PDF builder now rejects malformed input and caps export work
(200 chapters, 500,000 characters per chapter, and 2,000,000 characters
across the export). These limits protect the in-memory PDF generation path
from unexpectedly large stored records. The Streamlit wrapper catches
validation errors and reports that export is unavailable rather than
propagating a page-level exception.

The builder sets explicit PDF metadata: document title, account display name
as author, a generic NeuroLens subject, and NeuroLens as creator. Chapter
body text is not copied into metadata fields. The display name is already
printed in the PDF body, so the author metadata is not an additional
disclosure beyond the document's visible content. The PDF remains a readable,
unencrypted download; recipients can inspect its contents and metadata.

CI tests cover input limits, malformed input, safe wrapper handling, and
metadata field assignment. This does not constitute a hosted download test or
manual review in a real browser.
