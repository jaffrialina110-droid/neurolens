"""Validation for browser-recorded Ayna voice uploads."""

MAX_VOICE_UPLOAD_BYTES = 10 * 1024 * 1024
_ALLOWED_MIME_TYPES = {"audio/wav", "audio/x-wav"}


def is_valid_voice_recording(uploaded):
    """Accept only bounded WAV recordings with a matching RIFF/WAVE signature."""
    try:
        mime_type = (getattr(uploaded, "type", "") or "").strip().lower()
        if mime_type not in _ALLOWED_MIME_TYPES:
            return False

        data = uploaded.getvalue()
        if not isinstance(data, bytes) or not data:
            return False
        if len(data) > MAX_VOICE_UPLOAD_BYTES or len(data) < 12:
            return False

        return data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    except Exception:
        return False
