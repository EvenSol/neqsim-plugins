"""Check CLI failure signaling without a server."""

import asyncio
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
from mcp_session import response_failed, java_environment
from mcp_stdio import engineering_failed
from unittest.mock import AsyncMock, patch
import local_first
from mcp_session import available_tools


class StatusTest(unittest.TestCase):
    def test_hosted_secrets_stay_out_of_local_server(self):
        with patch.dict(
            "os.environ", {"NEQSIM_HOSTED_TOKEN": "dummy", "NEQSIM_OFFLINE": "1"}
        ):
            env = java_environment()
            self.assertNotIn("NEQSIM_HOSTED_TOKEN", env)
            self.assertEqual(env["NEQSIM_OFFLINE"], "1")

    def test_sdk_repeated_cursor_stops_discovery(self):
        page = SimpleNamespace(tools=[], nextCursor="repeat")
        listing = AsyncMock(side_effect=[page, page])
        with self.assertRaisesRegex(RuntimeError, "Repeated MCP"):
            asyncio.run(available_tools(SimpleNamespace(list_tools=listing)))

    def test_no_direct_retry_after_restriction_or_invocation(self):
        with (
            patch("importlib.util.find_spec", return_value=None),
            patch("mcp_stdio.shutil.which", return_value="java"),
            patch("mcp_stdio.start") as start,
            patch.object(local_first, "direct_lab") as fallback,
        ):
            session = start.return_value.__enter__.return_value
            session.tools.return_value = {}
            with self.assertRaisesRegex(RuntimeError, "restricted"):
                asyncio.run(local_first.execute("runFlash", {}))
            session.request.assert_not_called()
            session.tools.return_value = {"runFlash": {}}
            session.request.return_value = {"isError": True}
            self.assertTrue(asyncio.run(local_first.execute("runFlash", {}))["failed"])
            start.return_value.__exit__.side_effect = TimeoutError("cleanup")
            with self.assertRaisesRegex(TimeoutError, "cleanup"):
                asyncio.run(local_first.execute("runFlash", {}))
            self.assertEqual(session.request.call_count, 2)
            fallback.assert_not_called()

    def test_envelopes(self):
        for payload in (
            {"status": "blocked"},
            {"converged": False},
            {"success": False},
            {"status": "approval_required"},
            {"status": "success", "provenance": {"converged": False}},
            {"status": "success", "qualityGate": {"verdict": "FAILED"}},
        ):
            with self.subTest(payload=payload):
                self.assertTrue(engineering_failed({"structuredContent": payload}))
                self.assertTrue(
                    engineering_failed(
                        {"content": [{"type": "text", "text": json.dumps(payload)}]}
                    )
                )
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
