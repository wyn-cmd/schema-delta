import unittest

from schema_delta.core import BREAKING, COMPATIBLE, NEUTRAL, diff_schemas, format_text, summarize


def severities(findings):
    return [finding.severity for finding in findings]


class IdenticalSchemaTest(unittest.TestCase):
    def test_same_schema_reports_nothing(self):
        schema = {
            "type": "object",
            "required": ["id"],
            "properties": {"id": {"type": "integer", "minimum": 1}},
        }
        self.assertEqual(diff_schemas(schema, schema), [])
        self.assertEqual(format_text([]), "no differences")


class RequiredTest(unittest.TestCase):
    def test_new_required_field_is_breaking(self):
        old = {"type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}}
        new = {"type": "object", "required": ["id", "email"], "properties": {"id": {"type": "integer"}, "email": {"type": "string"}}}
        findings = diff_schemas(old, new)
        required = [f for f in findings if f.path == "$.required.email"]
        self.assertEqual(len(required), 1)
        self.assertEqual(required[0].severity, BREAKING)
        self.assertIn("became required", required[0].message)

    def test_dropped_requirement_is_compatible(self):
        old = {"type": "object", "required": ["id", "email"]}
        new = {"type": "object", "required": ["id"]}
        findings = diff_schemas(old, new)
        self.assertEqual(severities(findings), [COMPATIBLE])
        self.assertEqual(findings[0].path, "$.required.email")


class TypeTest(unittest.TestCase):
    def test_narrowed_type_is_breaking(self):
        findings = diff_schemas({"type": "number"}, {"type": "integer"})
        self.assertEqual(severities(findings), [BREAKING])
        self.assertIn("narrowed", findings[0].message)

    def test_widened_type_is_compatible(self):
        findings = diff_schemas({"type": "string"}, {"type": ["string", "null"]})
        self.assertEqual(severities(findings), [COMPATIBLE])
        self.assertIn("widened", findings[0].message)

    def test_added_type_constraint_is_breaking(self):
        findings = diff_schemas({"minimum": 0}, {"type": "integer", "minimum": 0})
        self.assertEqual(severities(findings), [BREAKING])

    def test_integer_to_number_is_widening(self):
        findings = diff_schemas({"type": "integer"}, {"type": "number"})
        self.assertEqual(severities(findings), [COMPATIBLE])

    def test_number_plus_integer_is_the_same_as_number(self):
        self.assertEqual(diff_schemas({"type": "number"}, {"type": ["number", "integer"]}), [])


class PropertyTest(unittest.TestCase):
    def test_removed_property_is_breaking(self):
        old = {"type": "object", "properties": {"id": {"type": "integer"}, "name": {"type": "string"}}}
        new = {"type": "object", "properties": {"id": {"type": "integer"}}}
        findings = diff_schemas(old, new)
        self.assertEqual(severities(findings), [BREAKING])
        self.assertEqual(findings[0].path, "$.properties.name")

    def test_added_property_is_compatible(self):
        old = {"type": "object", "properties": {"id": {"type": "integer"}}}
        new = {"type": "object", "properties": {"id": {"type": "integer"}, "tags": {"type": "array"}}}
        findings = diff_schemas(old, new)
        self.assertEqual(severities(findings), [COMPATIBLE])
        self.assertEqual(findings[0].path, "$.properties.tags")

    def test_nested_change_keeps_full_path(self):
        old = {"properties": {"owner": {"properties": {"name": {"type": "string"}}}}}
        new = {"properties": {"owner": {"properties": {"name": {"type": "string", "maxLength": 40}}}}}
        findings = diff_schemas(old, new)
        self.assertEqual(findings[0].path, "$.properties.owner.properties.name.maxLength")
        self.assertEqual(findings[0].severity, BREAKING)


class EnumTest(unittest.TestCase):
    def test_dropped_enum_value_is_breaking(self):
        findings = diff_schemas({"enum": ["admin", "editor", "viewer"]}, {"enum": ["admin", "editor"]})
        self.assertEqual(severities(findings), [BREAKING])
        self.assertIn("viewer", findings[0].message)

    def test_added_enum_value_is_compatible(self):
        findings = diff_schemas({"enum": ["admin"]}, {"enum": ["admin", "viewer"]})
        self.assertEqual(severities(findings), [COMPATIBLE])

    def test_mixed_type_enum_values_compare_by_value(self):
        findings = diff_schemas({"enum": [1, "1"]}, {"enum": ["1"]})
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, BREAKING)


class BoundTest(unittest.TestCase):
    def test_raised_minimum_is_breaking(self):
        findings = diff_schemas({"minimum": 0}, {"minimum": 5})
        self.assertEqual(severities(findings), [BREAKING])

    def test_raised_maximum_is_compatible(self):
        findings = diff_schemas({"maxLength": 40}, {"maxLength": 80})
        self.assertEqual(severities(findings), [COMPATIBLE])

    def test_added_pattern_is_breaking(self):
        findings = diff_schemas({"type": "string"}, {"type": "string", "pattern": "^[a-z]+$"})
        self.assertEqual(severities(findings), [BREAKING])


class ObjectShapeTest(unittest.TestCase):
    def test_closing_additional_properties_is_breaking(self):
        old = {"type": "object"}
        new = {"type": "object", "additionalProperties": False}
        findings = diff_schemas(old, new)
        self.assertEqual(severities(findings), [BREAKING])

    def test_removed_definition_is_neutral(self):
        old = {"$defs": {"address": {"type": "object"}}}
        new = {"$defs": {}}
        findings = diff_schemas(old, new)
        self.assertEqual(severities(findings), [NEUTRAL])

    def test_unresolved_reference_change_is_neutral(self):
        findings = diff_schemas({"$ref": "#/$defs/a"}, {"$ref": "#/$defs/b"})
        self.assertEqual(severities(findings), [NEUTRAL])
        self.assertIn("was not resolved", findings[0].message)


class SummaryTest(unittest.TestCase):
    def test_summary_counts_each_severity(self):
        old = {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "string"}}}
        new = {"type": "object", "properties": {"a": {"type": "string"}, "c": {"type": "string"}}}
        counts = summarize(diff_schemas(old, new))
        self.assertEqual(counts[BREAKING], 2)
        self.assertEqual(counts[COMPATIBLE], 1)
        self.assertEqual(counts[NEUTRAL], 0)

    def test_text_report_ends_with_totals(self):
        text = format_text(diff_schemas({"minimum": 0}, {"minimum": 5}))
        self.assertTrue(text.splitlines()[-1].endswith("0 neutral"))
        self.assertIn("breaking", text)


if __name__ == "__main__":
    unittest.main()
