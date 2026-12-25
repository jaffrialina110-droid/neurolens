"""Read-only preflight checks for Ayna SQLite relationship migration.

This module never changes schema or data. It can be used against a disposable
copy of the database before a separately reviewed migration is designed.
"""


def audit_ayna_relationships(connection):
    """Return orphan and cross-owner row counts without modifying the database."""
    checks = {
        "orphan_conversation_users": """
            SELECT COUNT(*)
            FROM ai_conversations AS c
            LEFT JOIN users AS u ON u.id = c.user_id
            WHERE u.id IS NULL
        """,
        "orphan_message_conversations": """
            SELECT COUNT(*)
            FROM ai_messages AS m
            LEFT JOIN ai_conversations AS c ON c.id = m.conversation_id
            WHERE c.id IS NULL
        """,
        "orphan_message_users": """
            SELECT COUNT(*)
            FROM ai_messages AS m
            LEFT JOIN users AS u ON u.id = m.user_id
            WHERE u.id IS NULL
        """,
        "message_conversation_owner_mismatches": """
            SELECT COUNT(*)
            FROM ai_messages AS m
            JOIN ai_conversations AS c ON c.id = m.conversation_id
            WHERE m.user_id IS NOT c.user_id
        """,
    }
    results = {}
    for name, query in checks.items():
        results[name] = int(connection.execute(query).fetchone()[0])
    results["ready_for_relationship_migration"] = not any(results.values())
    return results
