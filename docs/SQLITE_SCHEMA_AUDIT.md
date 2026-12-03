# SQLite schema audit utility

Use this tool only against a **disposable copy** of the staging SQLite database.
It opens the database in SQLite read-only mode and reports schema metadata:
table definitions, ordinary and generated/hidden columns (including
virtual-table hidden columns where supported), indexes, foreign keys, views,
triggers, integrity-check status, and foreign-key violations. Generated/hidden
column metadata is collected with SQLite's `table_xinfo` pragma rather than
the narrower `table_info` pragma. The report also records SQLite's
`user_version`, `application_id`, and database encoding to support migration
inventory and version planning. Index reporting includes expression-index
terms, key/auxiliary column flags, sort direction, and collation from
`index_xinfo`, in addition to uniqueness and partial-index metadata. Each
index report also includes its original `CREATE INDEX` SQL when SQLite stores
a definition, preserving expression and partial-index clauses for review.

It does not select application row values, export user records, or modify the
source database. The report may still reveal internal schema names, so keep it
inside the private staging workflow and do not publish it with real deployment
artifacts.

Run from the repository root:

```bash
python scripts/audit_sqlite_schema.py /path/to/disposable/neurolens_data.db
```

Write the JSON report to a local file:

```bash
python scripts/audit_sqlite_schema.py /path/to/disposable/neurolens_data.db --output schema-audit.json
```

The report writer refuses to use the source database as its output and creates
reports exclusively, so an existing output file is never silently replaced.

Run the isolated tests:

```bash
python -m unittest tests.test_sqlite_schema_audit -v
```

This is a preparation tool, not a migration script. It does not create a
Supabase schema, map identities, migrate data, or change application storage.
