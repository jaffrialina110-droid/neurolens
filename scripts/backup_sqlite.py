"""Create a consistent SQLite backup from an explicitly supplied disposable copy.

The source is opened read-only and copied with SQLite's online backup API.
The destination is validated before it is atomically published. This utility
does not make a hosting volume durable and must not be pointed at production.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import tempfile
from pathlib import Path


def create_backup(source_path: str | Path, destination_path: str | Path) -> dict[str, object]:
    """Back up a disposable SQLite database and validate the resulting file."""
    source = Path(source_path).expanduser().resolve()
    # Keep the destination's lexical path: resolve() follows symlinks, including
    # dangling ones, and would otherwise hide an already-occupied link path.
    destination = Path(os.path.abspath(Path(destination_path).expanduser()))

    if not source.is_file():
        raise FileNotFoundError("Source SQLite database does not exist.")
    if destination.is_symlink():
        if destination.resolve() == source:
            raise ValueError("Source and destination must be different files.")
        raise FileExistsError("Backup destination already exists; choose a new path.")
    if destination.resolve() == source:
        raise ValueError("Source and destination must be different files.")
    if destination.exists():
        raise FileExistsError("Backup destination already exists; choose a new path.")
    if not destination.parent.is_dir():
        raise FileNotFoundError("Backup destination directory does not exist.")

    temporary_path: Path | None = None
    source_connection: sqlite3.Connection | None = None
    target_connection: sqlite3.Connection | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)

        source_uri = source.as_uri() + "?mode=ro"
        source_connection = sqlite3.connect(source_uri, uri=True)
        target_connection = sqlite3.connect(temporary_path)
        source_connection.backup(target_connection, pages=256, sleep=0.05)

        integrity = target_connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise sqlite3.DatabaseError("Backup integrity check failed.")
        violations = target_connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise sqlite3.DatabaseError("Backup contains foreign-key violations.")

        target_connection.close()
        target_connection = None
        source_connection.close()
        source_connection = None
        # A same-directory hard link publishes atomically without replacing
        # a destination another process may have created during the backup.
        os.link(temporary_path, destination)
        temporary_path.unlink()
        temporary_path = None

        return {
            "status": "validated",
            "source": source.name,
            "backup": destination.name,
            "integrity_check": integrity,
            "foreign_key_violations": 0,
            "bytes": destination.stat().st_size,
        }
    finally:
        if target_connection is not None:
            target_connection.close()
        if source_connection is not None:
            source_connection.close()
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Back up a disposable SQLite database with SQLite's online backup API. "
            "Never use this command against production data."
        )
    )
    parser.add_argument("source", help="Path to a disposable SQLite database copy")
    parser.add_argument("destination", help="New backup file path; must not already exist")
    args = parser.parse_args()

    report = create_backup(args.source, args.destination)
    print(
        "Backup validated: "
        f"{report['backup']} ({report['bytes']} bytes); "
        f"integrity={report['integrity_check']}; "
        f"foreign-key violations={report['foreign_key_violations']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
