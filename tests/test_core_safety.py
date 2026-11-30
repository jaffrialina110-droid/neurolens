import importlib.util
import sys
import types
from pathlib import Path
import unittest
from unittest.mock import patch


class SessionState(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def __setattr__(self, name, value):
        self[name] = value


class CoreSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        streamlit_stub = types.ModuleType("streamlit")
        streamlit_stub.session_state = SessionState()
        spec = importlib.util.spec_from_file_location(
            "neurolens_core_under_test", root / "modules" / "core.py"
        )
        cls.core = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"streamlit": streamlit_stub}):
            spec.loader.exec_module(cls.core)

    def test_speech_text_is_serialized_and_script_terminators_are_escaped(self):
        hostile = "</script><script>${alert(1)}</script>\nsecond line"
        literal = self.core._speech_message_literal(hostile)
        self.assertNotIn("</script>", literal)
        self.assertNotIn("<script>", literal)
        self.assertIn("\\u003c/script\\u003e", literal)
        self.assertIn("${alert(1)}", literal)
        self.assertIn("\\n", literal)

    def test_speech_literal_is_valid_json_string(self):
        import json
        value = "Ayna says: `hello` \\ world"
        literal = self.core._speech_message_literal(value)
        self.assertEqual(json.loads(literal), value)


if __name__ == "__main__":
    unittest.main()
