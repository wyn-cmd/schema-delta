import argparse
import json
import sys

from .core import BREAKING, diff_schemas, format_text, summarize


def _load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def run(argv=None):
    parser = argparse.ArgumentParser(
        prog="schema_delta",
        description="Compare two JSON Schema files and report which changes break the old contract.",
    )
    parser.add_argument("old", help="schema that clients already depend on")
    parser.add_argument("new", help="candidate schema")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--allow-breaking", action="store_true", help="exit 0 even when breaking changes are present")
    parser.add_argument("--quiet", action="store_true", help="print nothing, rely on the exit code")
    args = parser.parse_args(argv)

    try:
        old_schema = _load(args.old)
    except FileNotFoundError:
        sys.stderr.write("cannot read %s\n" % args.old)
        return 2
    except json.JSONDecodeError as error:
        sys.stderr.write("%s is not valid JSON: %s\n" % (args.old, error))
        return 2

    try:
        new_schema = _load(args.new)
    except FileNotFoundError:
        sys.stderr.write("cannot read %s\n" % args.new)
        return 2
    except json.JSONDecodeError as error:
        sys.stderr.write("%s is not valid JSON: %s\n" % (args.new, error))
        return 2

    findings = diff_schemas(old_schema, new_schema)
    counts = summarize(findings)

    if not args.quiet:
        if args.json:
            sys.stdout.write(json.dumps({"findings": [f.as_dict() for f in findings], "summary": counts}, indent=2) + "\n")
        else:
            sys.stdout.write(format_text(findings) + "\n")

    if counts[BREAKING] and not args.allow_breaking:
        return 1
    return 0
