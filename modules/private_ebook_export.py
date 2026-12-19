"""Readable JSON export for chapters already decrypted in an unlocked private session.

This helper never reads the vault, derives keys, or accepts key material. Callers
must obtain chapters through the authenticated, unlocked-session path first.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any


def build_private_ebook_export(book_title: str, chapters: list[dict[str, Any]]) -> str:
    """Serialize only the explicit user-facing chapter fields to JSON."""
    if not isinstance(book_title, str) or not book_title.strip() or len(book_title) > 200:
        raise ValueError("A valid book title is required.")
    if not isinstance(chapters, list):
        raise ValueError("Chapters must be provided as a list.")

    safe_chapters = []
    for chapter in chapters:
        if not isinstance(chapter, dict):
            raise ValueError("Each chapter must be a dictionary.")
        chapter_id = chapter.get("id")
        title = chapter.get("title")
        category = chapter.get("category")
        content = chapter.get("content")
        created_at = chapter.get("created_at")
        if not all(isinstance(value, str) for value in (chapter_id, title, category, content, created_at)):
            raise ValueError("A chapter contains invalid or incomplete fields.")
        safe_chapters.append({
            "id": chapter_id,
            "title": title,
            "category": category,
            "content": content,
            "created_at": created_at,
        })

    payload = {
        "export_format": "neurolens-private-ebook-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "book_title": book_title.strip(),
        "notice": (
            "This file contains readable private writing. It is not encrypted. "
            "Store it securely and share it only with people you trust."
        ),
        "chapters": safe_chapters,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
