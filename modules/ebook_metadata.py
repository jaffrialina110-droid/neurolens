"""Encryption helpers for private eBook metadata.

These pure helpers deliberately do not access Streamlit, a database, or keys.
Callers must supply the already-unlocked user's existing encryption functions
and must enforce account ownership and private-vault session checks.
"""

from collections.abc import Callable, Mapping


class EbookMetadataError(ValueError):
    """Raised when eBook metadata is invalid or cannot be processed."""


def encrypt_ebook_metadata(
    title: str,
    category: str,
    encrypt_text: Callable[[str], str],
) -> dict[str, str]:
    """Encrypt title and category using a caller-supplied user-key encryptor."""
    if type(title) is not str or not title.strip():
        raise EbookMetadataError("Chapter title must be non-empty text.")
    if type(category) is not str or not category.strip():
        raise EbookMetadataError("Chapter category must be non-empty text.")
    if not callable(encrypt_text):
        raise EbookMetadataError("A valid encryption function is required.")

    encrypted_title = encrypt_text(title)
    encrypted_category = encrypt_text(category)
    if (
        type(encrypted_title) is not str or not encrypted_title
        or type(encrypted_category) is not str or not encrypted_category
    ):
        raise EbookMetadataError("Encryption did not return valid ciphertext.")

    # A caller must store these values only in encrypted columns.
    return {
        "encrypted_title": encrypted_title,
        "encrypted_category": encrypted_category,
    }


def decrypt_ebook_metadata(
    row: Mapping[str, object],
    decrypt_text: Callable[[str], str],
) -> dict[str, str]:
    """Decrypt encrypted metadata; missing/corrupt ciphertext fails closed."""
    if not isinstance(row, Mapping):
        raise EbookMetadataError("Metadata row is invalid.")
    if not callable(decrypt_text):
        raise EbookMetadataError("A valid decryption function is required.")

    title_ciphertext = row.get("encrypted_title")
    category_ciphertext = row.get("encrypted_category")
    if (
        type(title_ciphertext) is not str or not title_ciphertext
        or type(category_ciphertext) is not str or not category_ciphertext
    ):
        raise EbookMetadataError("Encrypted metadata is missing.")

    try:
        title = decrypt_text(title_ciphertext)
        category = decrypt_text(category_ciphertext)
    except Exception as exc:
        raise EbookMetadataError("Encrypted metadata could not be decrypted.") from exc

    if (
        type(title) is not str or not title.strip()
        or type(category) is not str or not category.strip()
    ):
        raise EbookMetadataError("Decrypted metadata is invalid.")

    return {"title": title, "category": category}
