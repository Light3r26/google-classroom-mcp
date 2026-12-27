import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from classroom_mcp.auth import SCOPES, is_configured, load_credentials, save_token, token_path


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

    def _token_file(self, directory, *, expiry_hours=1, refresh_token="refresh-marker", scopes=SCOPES):
        path = Path(directory) / "token.json"
        payload = {
            "token": "access-marker",
            "refresh_token": refresh_token,
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "client-marker",
            "client_secret": "secret-marker",
            "expiry": (datetime.now(timezone.utc) + timedelta(hours=expiry_hours)).isoformat(),
        }
        if scopes is not None:
            payload["scopes"] = list(scopes)
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_is_configured_only_reports_local_parseable_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "token.json"
            with patch.dict(os.environ, {"CLASSROOM_MCP_TOKEN": str(path)}):
                self.assertFalse(is_configured())
                self._token_file(directory)
                self.assertTrue(is_configured())
                # Scaduto ma rinnovabile: configurato, senza contattare Google.
                self._token_file(directory, expiry_hours=-1)
                self.assertTrue(is_configured())
                # Scaduto senza refresh token e scope extra registrati: non conformi.
                self._token_file(directory, expiry_hours=-1, refresh_token=None)
                self.assertFalse(is_configured())
                self._token_file(directory, scopes=tuple(SCOPES) + ("https://www.googleapis.com/auth/classroom.coursework.students",))
                self.assertFalse(is_configured())
                self._token_file(directory, scopes=None)
                self.assertFalse(is_configured())
                path.write_text('{"token": "MARKERSECRET123", oops', encoding="utf-8")
                self.assertFalse(is_configured())

    def test_load_credentials_errors_are_generic_and_chain_free(self):
        with tempfile.TemporaryDirectory(prefix="leakprobe-") as directory:
            path = Path(directory) / "token.json"
            path.write_text('{"token": "MARKERSECRET123", oops', encoding="utf-8")
            with patch.dict(os.environ, {"CLASSROOM_MCP_TOKEN": str(path)}):
                with self.assertRaises(RuntimeError) as error:
                    load_credentials()
            message = str(error.exception)
            self.assertNotIn("MARKERSECRET123", message)
            self.assertNotIn(directory, message)
            self.assertIsNone(error.exception.__cause__)

    def test_load_credentials_rejects_broader_stored_scopes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._token_file(directory, scopes=tuple(SCOPES) + ("https://www.googleapis.com/auth/classroom.coursework.students",))
            with patch.dict(os.environ, {"CLASSROOM_MCP_TOKEN": str(path)}):
                with self.assertRaises(RuntimeError) as error:
                    load_credentials()
            self.assertNotIn("coursework.students", str(error.exception))
            self.assertNotIn("access-marker", str(error.exception))

    def test_load_credentials_accepts_valid_token_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._token_file(directory)
            with patch.dict(os.environ, {"CLASSROOM_MCP_TOKEN": str(path)}):
                credentials = load_credentials()
            self.assertTrue(credentials.valid)
