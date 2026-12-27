import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from classroom_mcp.auth import SCOPES, save_token, token_path


class AuthTests(unittest.TestCase):
    def test_only_required_readonly_scopes(self):
        self.assertEqual(set(SCOPES), {"https://www.googleapis.com/auth/classroom.courses.readonly", "https://www.googleapis.com/auth/classroom.courseworkmaterials.readonly"})

    def test_token_private_and_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "private" / "token.json"
            save_token(path, "first")
            save_token(path, "second")
            self.assertEqual(path.read_text(), "second")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_token_location_can_be_overridden(self):
        with patch.dict(os.environ, {"CLASSROOM_MCP_TOKEN": "/tmp/classroom-test-token.json"}):
            self.assertEqual(token_path(), Path("/tmp/classroom-test-token.json"))
