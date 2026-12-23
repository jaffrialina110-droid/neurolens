"""Regression tests for Ayna voice upload validation."""

import unittest

from modules.audio_upload_security import (
    MAX_VOICE_UPLOAD_BYTES,
    is_valid_voice_recording,
)


class FakeUpload:
    def __init__(self, data, mime_type="audio/wav"):
        self.data = data
        self.type = mime_type

    def getvalue(self):
        return self.data


class AudioUploadSecurityTests(unittest.TestCase):
    def test_accepts_wav_with_matching_signature(self):
        self.assertTrue(is_valid_voice_recording(
            FakeUpload(b"RIFF" + b"\\x00\\x00\\x00\\x00" + b"WAVE" + b"audio")
        ))

    def test_rejects_wrong_mime_type(self):
        self.assertFalse(is_valid_voice_recording(
            FakeUpload(b"RIFF" + b"\\x00\\x00\\x00\\x00" + b"WAVE", "audio/webm")
        ))

    def test_rejects_mime_type_spoofing(self):
        self.assertFalse(is_valid_voice_recording(
            FakeUpload(b"not a wav recording")
        ))

    def test_rejects_empty_and_short_recordings(self):
        self.assertFalse(is_valid_voice_recording(FakeUpload(b"")))
        self.assertFalse(is_valid_voice_recording(FakeUpload(b"RIFF")))

    def test_rejects_recording_over_byte_limit(self):
        upload = FakeUpload(
            b"RIFF" + b"\\x00\\x00\\x00\\x00" + b"WAVE"
            + b"x" * MAX_VOICE_UPLOAD_BYTES
        )
        self.assertFalse(is_valid_voice_recording(upload))


if __name__ == "__main__":
    unittest.main()
