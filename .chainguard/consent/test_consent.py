"""Offline tests. Scratch directories are created under this project only."""
from contextlib import redirect_stdout
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
from itertools import combinations, product
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(".chainguard/consent/check.py")
FIXTURE = ROOT / SCRIPT.parent / "example"
spec = spec_from_file_location("consent_check", ROOT / SCRIPT)
tool = module_from_spec(spec)
spec.loader.exec_module(tool)


def read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def write(file, data):
    file.write_text(json.dumps(data), encoding="utf-8")


def cli(directory, *args):
    proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *args],
                          cwd=directory, text=True, capture_output=True, check=False)
    if proc.stderr:
        raise AssertionError("CLI emitted unexpected stderr")
    return proc.returncode, proc.stdout


class ConsentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "consent-fixture"
        shutil.copytree(FIXTURE, self.data)
        self.contract = self.data / "contract.json"
        self.web = self.data / "fixed" / "web.json"
        self.paper = self.data / "fixed" / "print.json"

    def result(self, code, expected):
        capture = StringIO()
        with redirect_stdout(capture):
            status = tool.check(self.contract, self.web.parent)
        report = capture.getvalue()
        for value in ("Cedar", "Flint", "Tides", "Paper", "desk-", "contact",
                      "example.invalid", "PRIVATE-MARKER", str(self.root)):
            self.assertNotIn(value, report)
        self.assertEqual(code, status)
        self.assertIn(expected, report)

    def test_cli_red_then_green(self):
        code, text = cli(ROOT, str(FIXTURE), "--exports", str(FIXTURE / "bad"))
        self.assertEqual(1, code)
        self.assertIn("web.json:4 WITHDRAWN", text)
        self.assertIn("print.json:2 WITHDRAWN", text)
        self.assertIn("print.json:1 MISSING", text)
        self.assertEqual(0, cli(ROOT, str(FIXTURE), "--exports", str(FIXTURE / "fixed"))[0])

    def test_unrelated_folder_then_opt_in(self):
        (self.root / SCRIPT.parent).mkdir(parents=True)
        shutil.copyfile(ROOT / SCRIPT, self.root / SCRIPT)
        other = self.root / "other fixture"
        self.data.rename(other)
        status, message = cli(self.root)
        self.assertEqual(0, status)
        self.assertIn("SKIP", message)
        self.assertEqual(2, cli(self.root, "missing fixture")[0])
        self.assertEqual(0, cli(self.root, str(other))[0])
        other.rename(self.data)
        self.assertEqual(0, cli(self.root)[0])
        shutil.copyfile(self.data / "bad" / "print.json", self.paper)
        self.assertEqual(1, cli(self.root)[0])

    def test_order_irrelevant(self):
        write(self.web, [{"session": "Tides"}, {"session": "Paper", "badge": "Cedar"}])
        self.result(0, "PASS")

    def test_same_values_different_associations(self):
        write(self.web, [{"session": "Tides", "badge": "Cedar"}, {"session": "Paper"}])
        self.result(1, "MISMATCH")

    def test_multiplicity_kept(self):
        write(self.paper, read(self.paper)[:-1])
        self.result(1, "print.json:1 MISSING")

    def test_duplicate_row_detected(self):
        write(self.paper, read(self.paper) + [read(self.paper)[0]])
        self.result(1, "EXCESS")

    def test_unknown_field_never_echoed(self):
        items = read(self.web)
        items[0]["PRIVATE-MARKER"] = "desk-z@example.invalid"
        write(self.web, items)
        self.result(1, "web.json:1 FIELD")

    def test_ungranted_contact(self):
        items = read(self.web)
        items[0]["contact"] = "desk-b@example.invalid"
        write(self.web, items)
        self.result(1, "FIELD")

    def test_nested_data(self):
        write(self.web, [{"badge": {"PRIVATE-MARKER": "hidden"}}])
        self.result(1, "SHAPE")

    def test_everyone_withdraws(self):
        source = read(self.contract)
        for person in source["people"]:
            for surface in ("print", "web"):
                person[surface]["withdraw"] = person[surface]["grant"]
        write(self.contract, source)
        write(self.web, [])
        write(self.paper, [])
        self.result(0, "PASS")

    def test_empty_arrays_cannot_hide_approved_rows(self):
        write(self.web, [])
        self.result(1, "MISSING")

    def test_invalid_data_fails_closed(self):
        for raw in ('[{"x":1, "x":2}]', '[{}] trailing', '[1]', '["PRIVATE-MARKER"]',
                    '[{"x":NaN}]', '[{},]', '{}', '[] []', '', '[[[['):
            with self.subTest(case=raw[:3]):
                self.web.write_text(raw, encoding="utf-8")
                self.result(2, "INVALID")

    def test_missing_surface(self):
        self.paper.unlink()
        self.result(2, "print.json:1 INVALID")

    def test_invalid_grants(self):
        data = read(self.contract)
        for rights in ({"grant": ["badge"], "withdraw": ["session"]},
                       {"grant": ["PRIVATE-MARKER"], "withdraw": []},
                       {"grant": ["session", "session"], "withdraw": []},
                       {"grant": ["badge"]}, {"grant": [], "withdraw": "badge"}):
            trial = deepcopy(data)
            trial["people"][0]["web"] = rights
            write(self.contract, trial)
            self.result(2, "contract.json:1 INVALID")

    def test_all_withdrawal_pairs(self):
        # Independent small oracle. Two surfaces x eight subsets per surface.
        names = ("tokenA", "tokenB", "tokenC")
        fields = {name: str(idx) for idx, name in enumerate(names)}
        subsets = [list(s) for i in range(4) for s in combinations(names, i)]
        for web, paper in product(subsets, repeat=2):
            person = {"fields": fields}
            for surface, revoked, target in (("web", web, self.web), ("print", paper, self.paper)):
                person[surface] = {"grant": list(names), "withdraw": revoked}
                row = {k: v for k, v in fields.items() if k not in revoked}
                write(target, [row] if row else [])
            write(self.contract, {"version": 1, "people": [person]})
            self.result(0, "PASS")
            if web or paper:
                write(self.web if web else self.paper, [fields])
                self.result(1, "WITHDRAWN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
