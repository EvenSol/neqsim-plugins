"""Check CLI failure signaling without a server."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "plugins/neqsim-session/skills/neqsim-session/scripts"
    ),
)
from mcp_session import response_failed


class StatusTest(unittest.TestCase):
    def test_envelopes(self):
        for payload in (
            {"status": "blocked"},
            {"status": "approval_required"},
            {"status": "success", "provenance": {"converged": False}},
            {"status": "success", "qualityGate": {"verdict": "FAILED"}},
        ):
            with self.subTest(payload=payload):
                text = SimpleNamespace(type="text", text=json.dumps(payload))
                self.assertTrue(
                    response_failed(SimpleNamespace(isError=False, content=[text]))
                )
                self.assertTrue(
                    response_failed(
                        SimpleNamespace(
                            isError=False, content=[], structuredContent=payload
                        )
                    )
                )
        self.assertTrue(response_failed(SimpleNamespace(isError=True)))
        self.assertFalse(
            response_failed(
                SimpleNamespace(
                    isError=False, content=[], structuredContent={"status": "success"}
                )
            )
        )


if __name__ == "__main__":
    unittest.main()
