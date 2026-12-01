# schema-delta

Compare an old JSON Schema with a new one and get a flat list of what changed, sorted by whether the change breaks the contract clients already rely on.

The question it answers is narrow and practical: if I publish this new schema today, which existing callers stop working? It does not validate documents and it does not need network access.

## Running it

There is nothing to install. Clone the repository and run it from the clone root with Python 3.8 or newer:

```
python3 -m schema_delta examples/v1.json examples/v2.json
```

Options:

- `--json` prints `{"findings": [...], "summary": {...}}` for CI or scripts to read.
- `--allow-breaking` keeps the report but exits 0, for a pipeline that only wants to log drift.
- `--quiet` prints nothing and leaves the decision to the exit code.

Exit codes: `0` no breaking changes, `1` at least one breaking change, `2` a file was missing or was not valid JSON.

## How a change is classified

Every finding is one of three severities, and the rule is directional: the first file is the published contract, the second is the candidate.

- `breaking` means a document that used to validate can now be rejected, or a field that old consumers read is no longer described. A new required property, a removed property, a narrowed type, a dropped enum value, a higher `minimum`, a lower `maximum`, an added `pattern`, a `format` swap, or `additionalProperties` moving to `false` all land here.
- `compatible` means the candidate accepts everything the old one did and more: a property or enum value added, a requirement dropped, a type widened, a bound loosened, a constraint removed.
- `neutral` means the diff cannot judge the impact from these two files alone, for example a `$ref` that points somewhere else or a definition that disappeared while references to it were not resolved. Neutral findings do not fail the run but they do appear in the report, because someone has to look.

## Example

`examples/v1.json` and `examples/v2.json` model a user record where the next version makes email mandatory, shortens the name limit, retires the viewer role and adds a tags array:

```
$ python3 -m schema_delta examples/v1.json examples/v2.json
breaking   $.properties.name.maxLength: maxLength moved from 80 to 64
breaking   $.properties.role.enum: value "viewer" dropped from enum
breaking   $.required.email: became required
compatible $.properties.email: property added
compatible $.properties.role.enum: value "owner" added to enum
compatible $.properties.tags: property added

3 breaking, 3 compatible, 0 neutral
```

The same comparison as JSON, trimmed to the first finding:

```
$ python3 -m schema_delta examples/v1.json examples/v2.json --json
{
  "findings": [
    {
      "path": "$.properties.name.maxLength",
      "severity": "breaking",
      "message": "maxLength moved from 80 to 64"
    },
```

## What it compares

Type sets (with `integer` understood as a subset of `number`), `required`, `properties`, `enum`, `const`, `minimum`, `maximum`, `minLength`, `maxLength`, `minItems`, `maxItems`, `minProperties`, `maxProperties`, `pattern`, `format`, `multipleOf`, `exclusiveMinimum`, `exclusiveMaximum`, `additionalProperties`, `uniqueItems`, `items` and the entries under `$defs` and `definitions`. Nesting is followed, so a finding deep inside an object keeps its full path such as `$.properties.owner.properties.name.maxLength`.

## What it does not do

- It does not resolve `$ref`, so a schema that moves a keyword behind a reference is reported as neutral rather than followed into the target file.
- It does not reason about `allOf`, `anyOf`, `oneOf`, `not` or `if/then/else`. Composition changes may pass without a finding.
- It compares the two documents it is given, so a `$defs` entry that nothing references still produces a finding when it changes.
- It reads `enum` members by value, which means `1` and `"1"` are different members, matching how a validator treats them.

## Tests

```
python3 -m unittest discover -s tests -t .
```

The suite covers the classification rules, the JSON output shape and the exit codes, and runs without any third party packages.

## License

MIT, see LICENSE.
