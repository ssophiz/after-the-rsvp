"""Compare synthetic public projections with the consent remaining after withdrawal."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

WHITESPACE = re.compile(r"[ \n\r\t]*")
SURFACES = ("web", "print")


class Invalid(ValueError):
    pass


def require(condition):
    if not condition:
        raise Invalid()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def reject(_):
    raise Invalid()


DECODER = json.JSONDecoder(object_pairs_hook=unique, parse_constant=reject)


def public_rows(text):
    # Parse a JSON array while preserving each object's first line.
    at = WHITESPACE.match(text).end()
    require(text[at:at + 1] == "[")
    at = WHITESPACE.match(text, at + 1).end()
    line, previous = 1, 0
    if text[at:at + 1] != "]":
        while True:
            line += text.count("\n", previous, at)
            previous = at
            row, at = DECODER.raw_decode(text, at)
            require(type(row) is dict)
            yield line, row
            at = WHITESPACE.match(text, at).end()
            if text[at:at + 1] != ",":
                break
            at = WHITESPACE.match(text, at + 1).end()
    require(text[at:at + 1] == "]" and WHITESPACE.fullmatch(text, at + 1))


def canonical(row):
    return tuple(sorted(row.items()))


def projection(contract):
    require(type(contract) is dict and set(contract) == {"version", "people"})
    require(type(contract["version"]) is int and contract["version"] == 1)
    people = contract["people"]
    require(type(people) is list and people)
    expected = {s: Counter() for s in SURFACES}
    stale = {s: set() for s in SURFACES}
    allowed = {s: set() for s in SURFACES}
    for person in people:
        require(type(person) is dict and set(person) == {"fields", *SURFACES})
        fields = person["fields"]
        require(type(fields) is dict and fields)
        require(all(k.strip() and type(v) is str and v.strip() for k, v in fields.items()))
        for surface in SURFACES:
            rights = person[surface]
            require(type(rights) is dict and set(rights) == {"grant", "withdraw"})
            for names in rights.values():
                require(type(names) is list and all(type(k) is str for k in names))
                require(len(names) == len(set(names)))
            grant, withdrawn = set(rights["grant"]), set(rights["withdraw"])
            require(withdrawn <= grant <= fields.keys())
            active = grant - withdrawn
            allowed[surface].update(active)
            if active:
                expected[surface][canonical({k: fields[k] for k in active})] += 1
            if withdrawn:
                stale[surface].add(canonical({k: fields[k] for k in grant}))
    return expected, stale, allowed


def compare(rows, expected, stale, allowed):
    # Consume exact matches first. Equal display values can belong to different people.
    left = expected.copy()
    findings = []
    for line, row in rows:
        if not row or not all(type(v) is str and v.strip() for v in row.values()):
            findings.append((line, "SHAPE", "Export nonempty flat text records only."))
            continue
        key = canonical(row)
        if left[key]:
            left[key] -= 1
        elif key in stale:
            findings.append((line, "WITHDRAWN", "Rebuild this surface after applying withdrawals."))
        elif key in expected:
            findings.append((line, "EXCESS", "Check duplicate rows and cached copies."))
        elif not row.keys() <= allowed:
            findings.append((line, "FIELD", "Project only fields granted on this surface."))
        else:
            findings.append((line, "MISMATCH", "Check row joins and per-person field selection."))
    missing = sum(left.values())
    if missing:
        findings.append((1, "MISSING", f"Rebuild this array with {missing} missing approved row(s)."))
    return findings


def check(contract, directory):
    label = "contract.json"
    try:
        data = DECODER.decode(contract.read_text(encoding="utf-8"))
        expected, stale, allowed = projection(data)
        messages = []
        for surface in SURFACES:
            label = surface + ".json"
            rows = public_rows((directory / label).read_text(encoding="utf-8"))
            for line, code, hint in compare(rows, expected[surface], stale[surface], allowed[surface]):
                messages.append(f"{label}:{line} {code} {hint}")
    except json.JSONDecodeError as error:
        print(f"{label}:{error.lineno} INVALID Check JSON syntax.")
        return 2
    except (ValueError, OSError, RecursionError):
        print(f"{label}:1 INVALID Check file presence, unique keys and the documented schema.")
        return 2
    if messages:
        for message in messages[:20]:
            print(message)
        print(f"FAIL {len(messages)} finding(s) across two publication surfaces.")
        return 1
    print("PASS Both public arrays exactly match current grants, including duplicate counts.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", nargs="?", type=Path, help="directory containing contract.json")
    parser.add_argument("--exports", type=Path, help="directory containing web.json and print.json")
    args = parser.parse_args()
    root = args.fixture or Path("consent-fixture")
    if args.fixture is None and args.exports is None and not root.exists():
        print("SKIP No project exports in consent-fixture/. Pass a fixture explicitly to require it.")
        return 0
    return check(root / "contract.json", args.exports or root / "fixed")


if __name__ == "__main__":
    sys.exit(main())
