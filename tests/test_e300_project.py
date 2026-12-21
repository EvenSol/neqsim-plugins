"""Persistent project bridge checks for portable E300 cases."""

import asyncio
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/neqsim/skills/neqsim/scripts"
REFERENCES = ROOT / "plugins/neqsim/skills/neqsim/references"
sys.path.insert(0, str(SCRIPTS))

import e300_case
import e300_project
import mcp_session


def response(data):
    return {"content": [{"type": "text", "text": json.dumps({"status": "success", "data": data})}]}


class Session:
    def __init__(self):
        self.calls = []

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        if name == "runProcess":
            return response({"report": {"status": "ok"}})
        request = json.loads(arguments["modelJson"])
        if request["action"] == "register":
            return response({"modelId": "model_abc", "revision": 1})
        if request["action"] == "saveProject":
            return response(
                {
                    "projectId": "12345678-1234-1234-1234-123456789abc",
                    "projectRevision": request.get("projectRevision", 0) + 1,
                    "definitionSha256": "a" * 64,
                }
            )
        if request["action"] == "openProject":
            return response({"modelId": "model_new", "definitionSha256": "a" * 64})
        raise AssertionError(request)


class E300Project(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case_bytes = (REFERENCES / "e300-train.json").read_bytes()
        cls.deck = (REFERENCES / "e300-train.e300").read_bytes()
        cls.record = e300_case.pack(e300_case.parse(cls.case_bytes), cls.deck)
        cls.saved_bytes = json.dumps(cls.record, indent=2).encode() + b"\n"

    def test_save_embeds_deck_and_returns_transferable_receipt(self):
        session = Session()
        receipt = asyncio.run(
            e300_project.save_project(
                session, self.record, self.saved_bytes, "train", "case-1"
            )
        )
        request = json.loads(session.calls[0][1]["modelJson"])
        fluid = request["processJson"]["fluid"]
        self.assertNotIn("e300FilePath", fluid)
        self.assertEqual(fluid["e300"]["text"].encode(), self.deck)
        self.assertEqual(fluid["e300"]["sha256"], hashlib.sha256(self.deck).hexdigest())
        self.assertNotIn("modelId", receipt)
        self.assertEqual(
            receipt["e300Sha256"], {"default": hashlib.sha256(self.deck).hexdigest()}
        )
        self.assertEqual(receipt["portableCaseSha256"], hashlib.sha256(self.saved_bytes).hexdigest())

    def test_append_uses_exact_durable_revision(self):
        session = Session()
        first = asyncio.run(
            e300_project.save_project(session, self.record, self.saved_bytes, "train", "1")
        )
        session.calls.clear()
        second = asyncio.run(
            e300_project.save_project(
                session, self.record, self.saved_bytes, "train", "2", first
            )
        )
        request = json.loads(session.calls[1][1]["modelJson"])
        self.assertEqual(request["projectId"], first["projectId"])
        self.assertEqual(request["projectRevision"], 1)
        self.assertEqual(second["projectRevision"], 2)

    def test_open_checks_digest_before_run(self):
        session = Session()
        receipt = asyncio.run(
            e300_project.save_project(session, self.record, self.saved_bytes, "train", "1")
        )
        session.calls.clear()
        result = asyncio.run(e300_project.open_project(session, receipt))
        self.assertEqual(result["data"]["report"]["status"], "ok")
        self.assertEqual(session.calls[-1], ("runProcess", {"processJson": "model_new"}))
        bad = dict(receipt, definitionSha256="b" * 64)
        session.calls.clear()
        with self.assertRaisesRegex(ValueError, "checksum"):
            asyncio.run(e300_project.open_project(session, bad))
        self.assertEqual(len(session.calls), 1)

    def test_receipt_and_dual_mcp_payloads_fail_closed(self):
        receipt = {
            "format": e300_project.FORMAT,
            "projectId": "id",
            "projectRevision": 1,
            "definitionSha256": "a" * 64,
            "portableCaseSha256": "b" * 64,
            "name": "n",
            "version": "v",
            "e300Sha256": {"default": "c" * 64},
        }
        self.assertEqual(e300_project.validate_receipt(receipt), receipt)
        with self.assertRaises(ValueError):
            e300_project.validate_receipt(dict(receipt, path="private"))
        with self.assertRaisesRegex(ValueError, "differ"):
            e300_project._json_response(
                {
                    "structuredContent": {"status": "success"},
                    "content": [{"type": "text", "text": '{"status":"error"}'}],
                }
            )

    def test_project_directory_is_explicit_and_absolute(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(
                mcp_session.os.environ,
                {"NEQSIM_MCP_PROJECT_DIRECTORY": directory},
                clear=False,
            ):
                args, _ = mcp_session.stdio_launch(Path("runner.jar"))
            self.assertIn(f"-Dneqsim.mcp.projectDirectory={directory}", args)
        with patch.dict(
            mcp_session.os.environ,
            {"NEQSIM_MCP_PROJECT_DIRECTORY": "relative"},
            clear=False,
        ), self.assertRaisesRegex(ValueError, "absolute"):
            mcp_session.stdio_launch(Path("runner.jar"))


if __name__ == "__main__":
    unittest.main()
