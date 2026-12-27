import unittest
from unittest.mock import Mock

from classroom_mcp.classroom import ClassroomClient, COURSE_FIELDS, MATERIAL_FIELDS


class ClassroomTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.response = self.session.get.return_value
        self.response.status_code = 200
        self.client = ClassroomClient(self.session)

    def test_courses_selects_and_filters_fields(self):
        self.response.json.return_value = {"courses": [{"id": "123", "courseState": "ACTIVE", "name": "private", "ownerId": "private"}], "nextPageToken": "next"}
        result = self.client.list_courses(10)
        self.assertEqual(result, {"courses": [{"id": "123", "courseState": "ACTIVE"}], "next_page_token": "next"})
        args, kwargs = self.session.get.call_args
        self.assertEqual(args[0], "https://classroom.googleapis.com/v1/courses")
        self.assertEqual(kwargs["params"], {"fields": COURSE_FIELDS, "pageSize": 10})
        self.assertFalse(kwargs["allow_redirects"])

    def test_materials_are_published_and_have_no_personal_fields(self):
        self.response.json.return_value = {"courseWorkMaterial": [{"id": "42", "state": "PUBLISHED", "title": "private", "creatorUserId": "private", "individualStudentsOptions": {"studentIds": ["private"]}}]}
        result = self.client.list_materials("123", page_token="next")
        self.assertEqual(result["materials"], [{"id": "42", "state": "PUBLISHED"}])
        args, kwargs = self.session.get.call_args
        self.assertEqual(args[0], "https://classroom.googleapis.com/v1/courses/123/courseWorkMaterials")
        self.assertEqual(kwargs["params"], {"fields": MATERIAL_FIELDS, "pageSize": 50, "courseWorkMaterialStates": "PUBLISHED", "pageToken": "next"})

    def test_bad_inputs_do_not_contact_api(self):
        for bad in ("../users", "abc/def", "https://example.org", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.client.list_materials(bad)
        for bad in (0, 101, True, -1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.client.list_courses(bad)
        self.session.get.assert_not_called()

    def test_remote_error_body_is_not_exposed(self):
        self.response.status_code = 403
        self.response.text = "sensitive account details"
        with self.assertRaises(RuntimeError) as error:
            self.client.list_courses()
        self.assertNotIn("sensitive", str(error.exception))
        self.assertIn("403", str(error.exception))


if __name__ == "__main__":
    unittest.main()
