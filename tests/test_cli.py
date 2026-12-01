import io
import json
import os
import tempfile
import unittest

from schema_delta.cli import run


# Write two schemas to a scratch directory and hand their paths back.
def write_pair(old, new):
    directory = tempfile.mkdtemp()
    old_path = os.path.join(directory, "old.json")
    new_path = os.path.join(directory, "new.json")
    with open(old_path, "w", encoding="utf-8") as handle:
        json.dump(old, handle)
    with open(new_path, "w", encoding="utf-8") as handle:
        json.dump(new, handle)
    return old_path, new_path


class ExitCodeTest(unittest.TestCase):
    def test_breaking_change_exits_one(self):
        old_path, new_path = write_pair({"type": "object"}, {"type": "object", "additionalProperties": False})
        self.assertEqual(run([old_path, new_path, "--quiet"]), 1)

    def test_compatible_change_exits_zero(self):
        old_path, new_path = write_pair({"minimum": 0}, {"minimum": -1})
        self.assertEqual(run([old_path, new_path, "--quiet"]), 0)

    def test_allow_breaking_overrides_the_failure_code(self):
        old_path, new_path = write_pair({"minimum": 0}, {"minimum": 5})
        self.assertEqual(run([old_path, new_path, "--quiet", "--allow-breaking"]), 0)

    def test_missing_file_exits_two(self):
        old_path, _ = write_pair({}, {})
        self.assertEqual(run([old_path, old_path + ".gone", "--quiet"]), 2)


class OutputTest(unittest.TestCase):
    def test_json_output_is_machine_readable(self):
        old_path, new_path = write_pair({"enum": ["a", "b"]}, {"enum": ["a"]})
        buffer = io.StringIO()
        import sys

        original = sys.stdout
        sys.stdout = buffer
        try:
            code = run([old_path, new_path, "--json"])
        finally:
            sys.stdout = original
        self.assertEqual(code, 1)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["summary"]["breaking"], 1)
        self.assertEqual(payload["findings"][0]["path"], "$.enum")

    def test_text_output_names_the_path(self):
        old_path, new_path = write_pair({"properties": {"id": {"type": "integer"}}}, {"properties": {"id": {"type": "string"}}})
        buffer = io.StringIO()
        import sys

        original = sys.stdout
        sys.stdout = buffer
        try:
            run([old_path, new_path])
        finally:
            sys.stdout = original
        self.assertIn("$.properties.id.type", buffer.getvalue())

    def test_quiet_prints_nothing(self):
        old_path, new_path = write_pair({"type": "object"}, {"type": "object"})
        buffer = io.StringIO()
        import sys

        original = sys.stdout
        sys.stdout = buffer
        try:
            run([old_path, new_path, "--quiet"])
        finally:
            sys.stdout = original
        self.assertEqual(buffer.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
