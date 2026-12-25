"""Read-only inventory of rows directly associated with one account.

Reports counts only. It does not return record contents, choose a retention
outcome, or delete/anonymize anything. This is a first-pass inventory, not
proof that all indirect or provider-held data has been found.
"""
from __future__ import annotations


def _quote_identifier(value: str) -> str:
    """Quote a SQLite identifier obtained from schema metadata."""
    return '"' + value.replace('"', '""') + '"'


def audit_account_deletion_dependencies(connection, user_id: str) -> dict:
    """Count rows whose account-reference columns equal the supplied ID.

    Scans ordinary SQLite tables for user_id and *_user_id columns. Only
    table/column names and row counts are returned; no row values are exposed.
    Prefer running this against a read-only copy of the intended database.
    """
    if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 128:
        raise ValueError("A valid account ID is required.")

    user = connection.execute(
        "SELECT 1 FROM users WHERE id = ? LIMIT 1", (user_id,)
    ).fetchone()
    if user is None:
        raise ValueError("The account could not be found.")

    tables = connection.execute(
        """
        SELECT name FROM sqlite_master
        WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
        """
    ).fetchall()

    references = []
    foreign_key_edges = []
    direct_reference_columns = {}
    for table_row in tables:
        table = table_row[0]
        columns = connection.execute(
            f"PRAGMA table_info({_quote_identifier(table)})"
        ).fetchall()
        foreign_keys = connection.execute(
            f"PRAGMA foreign_key_list({_quote_identifier(table)})"
        ).fetchall()
        for foreign_key in foreign_keys:
            foreign_key_edges.append({
                "foreign_key_id": foreign_key[0],
                "sequence": foreign_key[1],
                "child_table": table,
                "child_column": foreign_key[3],
                "parent_table": foreign_key[2],
                "parent_column": foreign_key[4],
                "on_delete": foreign_key[6],
            })
        reference_columns = [
            column[1] for column in columns
            if column[1] == "user_id" or column[1].endswith("_user_id")
        ]
        direct_reference_columns[table] = reference_columns
        for column in reference_columns:
            count = connection.execute(
                f"SELECT COUNT(*) FROM {_quote_identifier(table)} "
                f"WHERE {_quote_identifier(column)} = ?",
                (user_id,),
            ).fetchone()[0]
            if count:
                references.append({
                    "table": table,
                    "column": column,
                    "row_count": int(count),
                    "classification": "manual_review_required",
                })

    indirect_child_references = []
    fk_groups = {}
    for edge in foreign_key_edges:
        fk_groups.setdefault(
            (edge["child_table"], edge["foreign_key_id"]), []
        ).append(edge)

    for group in fk_groups.values():
        # A composite key must be compared as a tuple, never as independent columns.
        if len(group) != 1 or group[0]["parent_column"] is None:
            continue
        edge = group[0]
        parent_columns = direct_reference_columns.get(edge["parent_table"], [])
        if not parent_columns:
            continue
        parent = _quote_identifier(edge["parent_table"])
        parent_key = _quote_identifier(edge["parent_column"])
        child = _quote_identifier(edge["child_table"])
        child_key = _quote_identifier(edge["child_column"])
        predicates = " OR ".join(
            f"{_quote_identifier(column)} = ?" for column in parent_columns
        )
        sql = (
            f"SELECT COUNT(*) FROM {child} AS child "
            f"WHERE EXISTS (SELECT 1 FROM {parent} AS parent "
            f"WHERE parent.{parent_key} = child.{child_key} "
            f"AND ({predicates}))"
        )
        count = connection.execute(sql, tuple(user_id for _ in parent_columns)).fetchone()[0]
        if count:
            indirect_child_references.append({
                "table": edge["child_table"],
                "column": edge["child_column"],
                "parent_table": edge["parent_table"],
                "parent_column": edge["parent_column"],
                "row_count": int(count),
                "relationship_depth": 1,
                "classification": "manual_review_required",
            })

    return {
        "inventory_type": "direct_and_one_hop_fk_reference_counts_v1",
        "read_only": True,
        "complete_erasure_assessment": False,
        "references": references,
        "foreign_key_edges": foreign_key_edges,
        "indirect_child_references": indirect_child_references,
        "limitations": [
            "Counts cover only columns named user_id or ending in _user_id.",
            "Indirect child counts cover one foreign-key hop from directly account-referenced parent rows only.",
            "Multi-hop descendants, composite foreign keys, views, virtual tables, and external systems are not fully inventoried.",
            "External providers, backups, exports, logs, and deployed schema drift are outside this database connection.",
            "No row is classified for automatic deletion, anonymization, or legal retention.",
            "Counts are not a transactionally frozen snapshot unless the caller supplies a stable read-only snapshot.",
        ],
    }
