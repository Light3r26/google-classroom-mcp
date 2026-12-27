import json
import unittest
from unittest.mock import Mock, patch

from classroom_mcp.privacy import (
    clear_handles,
    project_courses,
    project_materials,
    project_status,
    resolve_course_id,
    resolve_page_token,
    scrub_text,
)


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        clear_handles()

    def tearDown(self):
        clear_handles()

    def test_scrub_removes_email_fiscal_code_urls_and_home_paths(self):
        cleaned = scrub_text(
            "contatta mario.rossi@esempio.it CF RSSMRA10A01H501U "
            "https://classroom.google.com/c/12345 salvato in /home/mstudente/x.pdf"
        )
        for secret in ("mario.rossi@esempio.it", "RSSMRA10A01H501U", "classroom.google.com", "/home/mstudente"):
            self.assertNotIn(secret, cleaned)
        self.assertIn("[omesso]", cleaned)

    def test_courses_expose_only_opaque_handle_and_state(self):
        projected = project_courses({
            "courses": [{
                "id": "12345",
                "courseState": "ACTIVE",
                "name": "Mario Rossi - 3A",
                "ownerId": "owner-secret",
                "enrollmentCode": "codice-segreto",
                "futureField": "non deve passare",
            }],
            "next_page_token": "RAW-PAGE-TOKEN",
        })
        encoded = dumps(projected)
        for leaked in ("12345", "RAW-PAGE-TOKEN", "Mario Rossi", "3A", "owner-secret", "codice-segreto", "non deve passare"):
            self.assertNotIn(leaked, encoded)
        self.assertEqual(projected["courses"][0]["course_state"], "ACTIVE")
        self.assertEqual(resolve_course_id(projected["courses"][0]["course_id"]), "12345")
        self.assertEqual(resolve_page_token(projected["next_page_token"]), "RAW-PAGE-TOKEN")

    def test_same_course_and_topic_keep_the_same_handle(self):
        first = project_courses({"courses": [{"id": "12345", "courseState": "ACTIVE"}], "next_page_token": None})
        second = project_courses({"courses": [{"id": "12345", "courseState": "ARCHIVED"}], "next_page_token": None})
        self.assertEqual(first["courses"][0]["course_id"], second["courses"][0]["course_id"])
        materials = project_materials({
            "materials": [
                {"id": "m1", "state": "PUBLISHED", "updateTime": "2026-01-01T10:00:00Z", "topicId": "topic-raw-1"},
                {"id": "m2", "state": "PUBLISHED", "updateTime": "2026-01-02T10:00:00Z", "topicId": "topic-raw-1"},
                {"id": "m3", "state": "PUBLISHED", "updateTime": "2026-01-03T10:00:00Z", "topicId": "topic-raw-2"},
            ],
            "next_page_token": None,
        })
        self.assertEqual(materials["materials"][0]["topic_id"], materials["materials"][1]["topic_id"])
        self.assertNotEqual(materials["materials"][0]["topic_id"], materials["materials"][2]["topic_id"])
        self.assertNotIn("topic-raw", dumps(materials))

    def test_materials_drop_titles_students_and_unknown_fields(self):
        projected = project_materials({
            "materials": [{
                "id": "42",
                "state": "PUBLISHED",
                "updateTime": "2026-01-01T12:00:00Z",
                "topicId": "7",
                "title": "Verifica di Mario Rossi",
                "description": "testo libero con mario.rossi@esempio.it",
                "creatorUserId": "creator-secret",
                "individualStudentsOptions": {"studentIds": ["student-secret"]},
                "materials": [{"driveFile": {"driveFile": {"id": "drive-secret"}}}],
                "futureField": "non deve passare",
            }],
            "next_page_token": "RAW-TOKEN",
        })
        encoded = dumps(projected)
        for leaked in ("42", "Verifica", "Mario Rossi", "mario.rossi@esempio.it", "creator-secret", "student-secret", "drive-secret", "RAW-TOKEN", "non deve passare"):
            self.assertNotIn(leaked, encoded)
        entry = projected["materials"][0]
        self.assertEqual(entry["state"], "PUBLISHED")
        self.assertEqual(entry["update_time"], "2026-01-01T12:00:00Z")
        self.assertEqual(resolve_page_token(projected["next_page_token"]), "RAW-TOKEN")

    def test_nested_and_nonconforming_values_are_dropped(self):
        projected = project_courses({
            "courses": [
                {"id": {"email": "mario.rossi@esempio.it", "name": "Mario Rossi"}, "courseState": "ACTIVE"},
                {"id": "ok-id", "courseState": "Mario Rossi mario.rossi@esempio.it"},
                "not-a-dict",
            ],
            "next_page_token": {"nested": "segreto"},
        })
        encoded = dumps(projected)
        for leaked in ("mario.rossi@esempio.it", "Mario Rossi", "segreto", "ok-id"):
            self.assertNotIn(leaked, encoded)
        self.assertEqual(projected["courses"], [{"course_state": "ACTIVE"}, {"course_id": projected["courses"][1]["course_id"]}])
        self.assertIsNone(projected["next_page_token"])
        materials = project_materials({
            "materials": [{"id": "m1", "state": ["PUBLISHED"], "updateTime": "ieri mario.rossi@esempio.it"}],
            "next_page_token": None,
        })
        self.assertNotIn("PUBLISHED", dumps(materials["materials"][0].get("state", "")))
        self.assertNotIn("update_time", materials["materials"][0])
        self.assertNotIn("esempio.it", dumps(materials))

    def test_handles_are_scoped_and_unknown_handles_fail_closed(self):
        projected = project_courses({"courses": [{"id": "12345", "courseState": "ACTIVE"}], "next_page_token": "tok"})
        course_handle = projected["courses"][0]["course_id"]
        page_handle = projected["next_page_token"]
        with self.assertRaises(ValueError):
            resolve_page_token(course_handle)
        with self.assertRaises(ValueError):
            resolve_course_id(page_handle)
        with self.assertRaises(ValueError):
            resolve_course_id("course-inesistente")
        with self.assertRaises(ValueError):
            resolve_page_token("page-inesistente")
        # Nessun passthrough per i cursori: un token grezzo non e' accettato.
        with self.assertRaises(ValueError):
            resolve_page_token("RAW-PAGE-TOKEN")

    def test_raw_course_id_passes_only_if_valid(self):
        self.assertEqual(resolve_course_id("AbC-123_x"), "AbC-123_x")
        for bad in ("../users", "abc/def", "https://example.org", "", "course-", 123, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                resolve_course_id(bad)
        with self.assertRaises(ValueError) as error:
            resolve_course_id("https://example.org/corso-segreto")
        self.assertNotIn("corso-segreto", str(error.exception))

    def test_status_projection_is_only_the_boolean(self):
        self.assertEqual(project_status(True), {"configured": True})
        self.assertEqual(project_status(False), {"configured": False})
        self.assertEqual(project_status(None), {"configured": False})

    def test_tool_projects_client_payload_and_resolves_handles(self):
        from classroom_mcp import server

        fake = Mock()
        fake.list_courses.return_value = {
            "courses": [{"id": "999", "courseState": "ACTIVE", "name": "Mario Rossi"}],
            "next_page_token": "RAW2",
        }
        fake.list_materials.return_value = {
            "materials": [{"id": "42", "state": "PUBLISHED", "creatorUserId": "creator-secret", "updateTime": "2026-01-01T12:00:00Z", "topicId": "7"}],
            "next_page_token": None,
        }
        with patch.object(server, "_client", return_value=fake):
            listing = server.list_courses(10)
            encoded = dumps(listing)
            for leaked in ("999", "RAW2", "Mario Rossi"):
                self.assertNotIn(leaked, encoded)
            course_handle = listing["courses"][0]["course_id"]
            materials = server.list_materials(course_handle)
            self.assertEqual(fake.list_materials.call_args.args[0], "999")
            encoded = dumps(materials)
            for leaked in ("42", "creator-secret", "topicId"):
                self.assertNotIn(leaked, encoded)
            self.assertEqual(materials["materials"][0]["update_time"], "2026-01-01T12:00:00Z")

    def test_tool_replaces_unexpected_errors_with_generic_message(self):
        from classroom_mcp import server

        fake = Mock()
        fake.list_courses.side_effect = ConnectionError("GET /courses/12345 in /home/mstudente con token-segreto")
        with patch.object(server, "_client", return_value=fake):
            with self.assertRaises(RuntimeError) as error:
                server.list_courses()
        message = str(error.exception)
        self.assertNotIn("12345", message)
        self.assertNotIn("/home/", message)
        self.assertNotIn("token-segreto", message)
        self.assertIsNone(error.exception.__cause__)


if __name__ == "__main__":
    unittest.main()
