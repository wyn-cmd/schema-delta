import json

# A breaking change means a document that validated against the old schema
# can now be rejected, or a property old consumers read is no longer described.
BREAKING = "breaking"
COMPATIBLE = "compatible"
NEUTRAL = "neutral"

# Report order, most urgent first.
RANK = {BREAKING: 0, COMPATIBLE: 1, NEUTRAL: 2}

# Keywords whose value is a number and whose direction decides strictness.
# "up" means a larger number is stricter, "down" the opposite.
BOUNDS = (
    ("minimum", "up"),
    ("maximum", "down"),
    ("minLength", "up"),
    ("maxLength", "down"),
    ("minItems", "up"),
    ("maxItems", "down"),
    ("minProperties", "up"),
    ("maxProperties", "down"),
)

# Keywords compared by simple equality, where any change tightens the contract.
STRICT_ON_CHANGE = ("pattern", "format", "multipleOf", "exclusiveMinimum", "exclusiveMaximum")


class Finding:
    def __init__(self, path, severity, message):
        self.path = path
        self.severity = severity
        self.message = message

    def as_dict(self):
        return {"path": self.path, "severity": self.severity, "message": self.message}

    def __repr__(self):
        return "Finding(%r, %r, %r)" % (self.path, self.severity, self.message)

    def __eq__(self, other):
        if other is self:
            return True
        if not isinstance(other, Finding):
            return NotImplemented
        return (self.path, self.severity, self.message) == (other.path, other.severity, other.message)


def _canon(value):
    # Stable text form so enum members of mixed types compare by value only.
    return json.dumps(value, sort_keys=True)


def _path(base, key):
    return "%s.%s" % (base, key) if base else key


def _types(schema):
    raw = schema.get("type")
    if raw is None:
        return None
    if isinstance(raw, str):
        return {raw}
    return set(raw)


def _names(values):
    return ", ".join(sorted(values))


# In JSON Schema an integer is also a number, so "number" already covers
# "integer" when deciding whether one type set is stricter than another.
SUBTYPES = {"number": ("integer",)}


def _expand(types):
    wide = set(types)
    for name in list(types):
        wide.update(SUBTYPES.get(name, ()))
    return wide


def _diff(old, new, path, out):
    if not isinstance(old, dict) or not isinstance(new, dict):
        if old != new:
            out.append(Finding(path, NEUTRAL, "schema replaced with a different value type"))
        return

    old_ref = old.get("$ref")
    new_ref = new.get("$ref")
    if old_ref != new_ref:
        # The referenced documents are not loaded, so the impact of the swap
        # cannot be judged here. Say so instead of guessing.
        out.append(Finding(_path(path, "$ref"), NEUTRAL, "reference moved from %s to %s and was not resolved" % (old_ref, new_ref)))
        return

    old_types = _types(old)
    new_types = _types(new)
    if old_types != new_types:
        if new_types is None:
            out.append(Finding(_path(path, "type"), COMPATIBLE, "type constraint removed"))
        elif old_types is None:
            out.append(Finding(_path(path, "type"), BREAKING, "type constraint added as %s" % _names(new_types)))
        elif _expand(new_types) < _expand(old_types):
            out.append(Finding(_path(path, "type"), BREAKING, "type narrowed from %s to %s" % (_names(old_types), _names(new_types))))
        elif _expand(old_types) < _expand(new_types):
            out.append(Finding(_path(path, "type"), COMPATIBLE, "type widened from %s to %s" % (_names(old_types), _names(new_types))))
        elif _expand(old_types) == _expand(new_types):
            # Same accepted values written two ways, for example number against
            # number plus integer. Nothing for a client to react to.
            pass
        else:
            out.append(Finding(_path(path, "type"), BREAKING, "type changed from %s to %s" % (_names(old_types), _names(new_types))))

    req_path = _path(path, "required")
    old_req = set(old.get("required") or [])
    new_req = set(new.get("required") or [])
    for name in sorted(new_req - old_req):
        out.append(Finding(_path(req_path, name), BREAKING, "became required"))
    for name in sorted(old_req - new_req):
        out.append(Finding(_path(req_path, name), COMPATIBLE, "no longer required"))

    old_props = old.get("properties")
    new_props = new.get("properties")
    old_props = old_props if isinstance(old_props, dict) else {}
    new_props = new_props if isinstance(new_props, dict) else {}
    props_path = _path(path, "properties")
    for name in sorted(set(old_props) - set(new_props)):
        out.append(Finding(_path(props_path, name), BREAKING, "property removed"))
    for name in sorted(set(new_props) - set(old_props)):
        out.append(Finding(_path(props_path, name), COMPATIBLE, "property added"))
    for name in sorted(set(old_props) & set(new_props)):
        _diff(old_props[name], new_props[name], _path(props_path, name), out)

    enum_path = _path(path, "enum")
    old_enum = old.get("enum")
    new_enum = new.get("enum")
    if old_enum is None and isinstance(new_enum, list):
        out.append(Finding(enum_path, BREAKING, "enum constraint added with %d values" % len(new_enum)))
    elif isinstance(old_enum, list) and new_enum is None:
        out.append(Finding(enum_path, COMPATIBLE, "enum constraint removed"))
    elif isinstance(old_enum, list) and isinstance(new_enum, list):
        old_set = {_canon(v) for v in old_enum}
        new_set = {_canon(v) for v in new_enum}
        for value in sorted(old_set - new_set):
            out.append(Finding(enum_path, BREAKING, "value %s dropped from enum" % value))
        for value in sorted(new_set - old_set):
            out.append(Finding(enum_path, COMPATIBLE, "value %s added to enum" % value))

    if old.get("const") != new.get("const"):
        if "const" in new and "const" not in old:
            out.append(Finding(_path(path, "const"), BREAKING, "const constraint added as %s" % _canon(new.get("const"))))
        elif "const" in old and "const" not in new:
            out.append(Finding(_path(path, "const"), COMPATIBLE, "const constraint removed"))
        else:
            out.append(Finding(_path(path, "const"), BREAKING, "const moved from %s to %s" % (_canon(old.get("const")), _canon(new.get("const")))))

    for key, direction in BOUNDS:
        old_value = old.get(key)
        new_value = new.get(key)
        if old_value == new_value:
            continue
        key_path = _path(path, key)
        if new_value is None:
            out.append(Finding(key_path, COMPATIBLE, "%s constraint removed" % key))
        elif old_value is None:
            out.append(Finding(key_path, BREAKING, "%s constraint added as %s" % (key, new_value)))
        else:
            # Bounds that are not both numbers cannot be ordered, so report
            # the change without guessing whether it is stricter.
            try:
                tighter = new_value > old_value if direction == "up" else new_value < old_value
            except TypeError:
                out.append(Finding(key_path, NEUTRAL, "%s changed between incomparable values %s and %s" % (key, _canon(old_value), _canon(new_value))))
                continue
            out.append(Finding(key_path, BREAKING if tighter else COMPATIBLE, "%s moved from %s to %s" % (key, old_value, new_value)))

    for key in STRICT_ON_CHANGE:
        old_value = old.get(key)
        new_value = new.get(key)
        if old_value == new_value:
            continue
        key_path = _path(path, key)
        if new_value is None:
            out.append(Finding(key_path, COMPATIBLE, "%s constraint removed" % key))
        elif old_value is None:
            out.append(Finding(key_path, BREAKING, "%s constraint added as %s" % (key, new_value)))
        else:
            out.append(Finding(key_path, BREAKING, "%s moved from %s to %s" % (key, old_value, new_value)))

    old_ap = old.get("additionalProperties", True)
    new_ap = new.get("additionalProperties", True)
    if old_ap != new_ap:
        ap_path = _path(path, "additionalProperties")
        if new_ap is False and old_ap is not False:
            out.append(Finding(ap_path, BREAKING, "unknown properties are now rejected"))
        elif old_ap is False and new_ap is not False:
            out.append(Finding(ap_path, COMPATIBLE, "unknown properties are allowed again"))
        elif isinstance(old_ap, dict) and isinstance(new_ap, dict):
            _diff(old_ap, new_ap, ap_path, out)
        else:
            out.append(Finding(ap_path, NEUTRAL, "additionalProperties changed from %s to %s" % (_canon(old_ap), _canon(new_ap))))

    old_unique = old.get("uniqueItems", False)
    new_unique = new.get("uniqueItems", False)
    if old_unique != new_unique:
        out.append(Finding(_path(path, "uniqueItems"), BREAKING if new_unique else COMPATIBLE, "uniqueItems moved from %s to %s" % (_canon(old_unique), _canon(new_unique))))

    old_items = old.get("items")
    new_items = new.get("items")
    items_path = _path(path, "items")
    if isinstance(old_items, dict) and isinstance(new_items, dict):
        _diff(old_items, new_items, items_path, out)
    elif old_items != new_items:
        out.append(Finding(items_path, NEUTRAL, "items keyword changed shape and was not compared further"))

    for keyword in ("$defs", "definitions"):
        old_defs = old.get(keyword)
        new_defs = new.get(keyword)
        if not isinstance(old_defs, dict) and not isinstance(new_defs, dict):
            continue
        old_defs = old_defs if isinstance(old_defs, dict) else {}
        new_defs = new_defs if isinstance(new_defs, dict) else {}
        defs_path = _path(path, keyword)
        for name in sorted(set(old_defs) & set(new_defs)):
            _diff(old_defs[name], new_defs[name], _path(defs_path, name), out)
        for name in sorted(set(new_defs) - set(old_defs)):
            out.append(Finding(_path(defs_path, name), COMPATIBLE, "definition added"))
        for name in sorted(set(old_defs) - set(new_defs)):
            out.append(Finding(_path(defs_path, name), NEUTRAL, "definition removed, check references by hand"))


def diff_schemas(old, new, path="$"):
    findings = []
    _diff(old, new, path, findings)
    findings.sort(key=lambda f: (RANK[f.severity], f.path, f.message))
    return findings


def summarize(findings):
    counts = {BREAKING: 0, COMPATIBLE: 0, NEUTRAL: 0}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def format_text(findings):
    if not findings:
        return "no differences"
    lines = ["%-10s %s: %s" % (f.severity, f.path, f.message) for f in findings]
    counts = summarize(findings)
    lines.append("")
    lines.append("%d breaking, %d compatible, %d neutral" % (counts[BREAKING], counts[COMPATIBLE], counts[NEUTRAL]))
    return "\n".join(lines)
