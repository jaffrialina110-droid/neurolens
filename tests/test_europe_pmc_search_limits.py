"""Regression tests for bounded Europe PMC research searches."""
import ast
import json
import unittest
from unittest.mock import patch
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)
FUNCTION = next(
    node for node in TREE.body
    if isinstance(node, ast.FunctionDef) and node.name == "search_europe_pmc"
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.read_limit = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        self.read_limit = limit
        return self.payload[:limit]


class EuropePmcSearchLimitTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.errors = []
        self.response = FakeResponse(
            json.dumps({"resultList": {"result": [{"title": "Paper"}]}}).encode()
        )

        namespace = {
            "json": json,
            "urlencode": urlencode,
            "Request": Request,
            "st": type("Streamlit", (), {
                "error": staticmethod(self.errors.append)
            })(),
        }
        module = ast.Module(body=[FUNCTION], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, "app.py", "exec"), namespace)
        self.search = namespace["search_europe_pmc"]

    def run_search(self, query, page_size):
        # The production function imports urlopen inside its body, so patch
        # the urllib.request module attribute at call time.
        with patch("urllib.request.urlopen", side_effect=lambda request, timeout: self._fake_urlopen(request, timeout)):
            return self.search(query, page_size)

    def _fake_urlopen(self, request, timeout):
        self.calls.append((request, timeout))
        return self.response

    def test_rejects_invalid_or_oversized_inputs_without_network(self):
        for query, size in (
            (None, 10),
            ("   ", 10),
            ("x" * 501, 10),
            ("brain", True),
            ("brain", 1000),
        ):
            with self.subTest(query=query, size=size):
                self.assertEqual(self.run_search(query, size), [])
        self.assertEqual(self.calls, [])

    def test_valid_search_uses_fixed_endpoint_timeout_and_response_limit(self):
        result = self.run_search("cognitive neuroscience", 5)
        self.assertEqual(result, [{"title": "Paper"}])
        request, timeout = self.calls[0]
        self.assertTrue(request.full_url.startswith(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
        ))
        self.assertEqual(timeout, 20)
        self.assertEqual(self.response.read_limit, 2_000_001)

    def test_oversized_provider_response_fails_closed(self):
        self.response.payload = b"x" * 2_000_001
        self.assertEqual(self.run_search("brain", 10), [])
        self.assertEqual(len(self.errors), 1)

    def test_unexpected_provider_structure_returns_empty_list(self):
        self.response.payload = json.dumps({"resultList": []}).encode()
        self.assertEqual(self.run_search("brain", 10), [])


if __name__ == "__main__":
    unittest.main()
