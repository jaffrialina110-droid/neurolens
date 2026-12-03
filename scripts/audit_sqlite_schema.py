"""Read-only SQLite schema inspector for migration readiness.

The tool reports schema metadata only. It never selects application row values,
exports records, or modifies the source database.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path
from typing import Any


def _quote_identifier(value: str) -> str:
    """Quote a SQLite identifier obtained from sqlite_master/PRAGMA metadata."""
    return '"' + value.replace('"', '""') + '"'


def inspect_database(database_path: str | Path) -> dict[str, Any]:
    """Return table/column/index/foreign-key metadata without reading row data."""
    path = Path(database_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"SQLite database file not found: {path}")

    uri = path.as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        schema_objects = [
            {
                "type": row["type"],
                "name": row["name"],
                "table_name": row["tbl_name"],
                "create_sql": row["sql"],
            }
            for row in connection.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_master "
                "WHERE type IN ('view', 'trigger') "
                "ORDER BY type, name"
            ).fetchall()
        ]
        tables = connection.execute(
            "SELECT name, sql FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        ).fetchall()

        table_reports = []
        for table in tables:
            name = table["name"]
            quoted = _quote_identifier(name)
            columns = [
                {
                    "cid": row["cid"],
                    "name": row["name"],
                    "type": row["type"],
                    "not_null": bool(row["notnull"]),
                    "default": row["dflt_value"],
                    "primary_key_position": row["pk"],
                    "hidden": row["hidden"],
                }
                for row in connection.execute(
                    f"PRAGMA table_xinfo({quoted})"
                ).fetchall()
            ]

            foreign_keys = [
                {
                    "id": row["id"],
                    "sequence": row["seq"],
                    "referenced_table": row["table"],
                    "from_column": row["from"],
                    "to_column": row["to"],
                    "on_update": row["on_update"],
                    "on_delete": row["on_delete"],
                }
                for row in connection.execute(
                    f"PRAGMA foreign_key_list({quoted})"
                ).fetchall()
            ]

            indexes = []
            for index in connection.execute(
                f"PRAGMA index_list({quoted})"
            ).fetchall():
                index_name = index["name"]
                index_definition = connection.execute(
                    "SELECT sql FROM sqlite_master WHERE type = 'index' AND name = ?",
                    (index_name,),
                ).fetchone()
                indexes.append(
                    {
                        "name": index_name,
                        "create_sql": index_definition["sql"] if index_definition else None,
                        "unique": bool(index["unique"]),
                        "origin": index["origin"],
                        "partial": bool(index["partial"]),
                        "columns": [
                            item["name"]
                            for item in connection.execute(
                                f"PRAGMA index_info({_quote_identifier(index_name)})"
                            ).fetchall()
                        ],
                        # index_xinfo also reports expression-index terms,
                        # sort direction, collation, and auxiliary rowid terms.
                        "key_columns": [
                            {
                                "sequence": item["seqno"],
                                "column_id": item["cid"],
                                "name": item["name"],
                                "descending": bool(item["desc"]),
                                "collation": item["coll"],
                                "is_key": bool(item["key"]),
                            }
                            for item in connection.execute(
                                f"PRAGMA index_xinfo({_quote_identifier(index_name)})"
                            ).fetchall()
                        ],
                    }
                )

            table_reports.append(
                {
                    "name": name,
                    "create_sql": table["sql"],
                    "columns": columns,
                    "foreign_keys": foreign_keys,
                    "indexes": indexes,
                }
            )

        foreign_key_violations = [
            dict(row)
            for row in connection.execute("PRAGMA foreign_key_check").fetchall()
        ]
        # These database-level markers are useful when planning ordered,
        # versioned migrations; they contain no application row data.
        database_metadata = {
            "user_version": connection.execute("PRAGMA user_version").fetchone()[0],
            "application_id": connection.execute("PRAGMA application_id").fetchone()[0],
            "encoding": connection.execute("PRAGMA encoding").fetchone()[0],
        }
        return {
            "database": path.name,
            "mode": "read_only_schema_metadata",
            "database_metadata": database_metadata,
            "integrity_check": integrity,
            "foreign_key_violations": foreign_key_violations,
            "schema_objects": schema_objects,
            "tables": table_reports,
        }
    finally:
        connection.close()



def write_report(report: dict[str, Any], output_path: str | Path, database_path: str | Path) -> Path:
    """Create a new JSON report without ever replacing the source or an existing file."""
    source = Path(database_path).expanduser().resolve()
    # Preserve the lexical output path so dangling symlinks remain visible.
    # Opening a dangling symlink with mode "x" can otherwise create its target.
    output = Path(os.path.abspath(Path(output_path).expanduser()))
    if output.is_symlink():
        if output.resolve() == source:
            raise ValueError("Report output must not be the source database path.")
        raise FileExistsError("Report output already exists; choose a new path.")
    if output.resolve() == source:
        raise ValueError("Report output must not be the source database path.")

    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    # O_EXCL prevents overwrites (including a final-component symlink race),
    # while 0o600 keeps schema details private from other local users.
    descriptor = os.open(
        output,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o600,
    )
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(rendered)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect SQLite schema metadata without exporting user data."
    )
    parser.add_argument("database", help="Path to a disposable SQLite database copy")
    parser.add_argument(
        "--output",
        help="Optional JSON report path. Defaults to standard output.",
    )
    args = parser.parse_args()

    report = inspect_database(args.database)
    if args.output:
        write_report(report, args.output, args.database)
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
