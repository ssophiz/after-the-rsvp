# After the RSVP

**When a speaker withdraws, does the printer find out?**

A speaker cancels their web listing. They still want their session title in the
printed programme, without their badge name. A second speaker keeps the same
badge name. A third runs a session with the same title. A search for either
string would block legitimate listings. Checking each complete row and the
number of copies lets us catch the stale pairing while keeping the other two.

| Surface | Old listing | What should still appear |
| --- | --- | --- |
| Web | Cedar · Tides | Only the other speakers' listings |
| Print | Cedar · Tides | Tides, twice across two speakers, both without a badge |

This pre-event release includes a portable Python check and synthetic examples.
It runs offline. All sample contacts use the reserved `.invalid` domain.

## Reproduce the failure and fix

Run from this folder using Python 3.9+ and its standard library. Local tests used
Python 3.13.13. On Windows you can substitute `python` for `python3`.
No package installation, network, API key, account or live data is needed.

```sh
python3 -I -B .chainguard/consent/check.py .chainguard/consent/example --exports .chainguard/consent/example/bad
```

Expected exit code 1. The old badge is still on a printed row, so one approved
title-only copy is also missing. Two bad rows account for the three findings.

```text
web.json:4 WITHDRAWN Rebuild this surface after applying withdrawals.
print.json:2 WITHDRAWN Rebuild this surface after applying withdrawals.
print.json:1 MISSING Rebuild this array with 1 missing approved row(s).
FAIL 3 finding(s) across two publication surfaces.
```

Remove the withdrawn speaker from the web export. Keep both approved copies
of the title in print and remove the withdrawn badge from the first copy.

```sh
python3 -I -B .chainguard/consent/check.py .chainguard/consent/example
python3 -I -B .chainguard/consent/test_consent.py
```

The first command should exit 0 and print `PASS`. The second runs 15 tests.
One enumerates all 64 pairs of withdrawal subsets for three fields across
two surfaces and restores a stale row in each of the 63 cases with a withdrawal.
Another copies the checker to a fresh local directory and exercises discovery,
explicit opt-in, success and a print regression. That folder is removed after
the test.

## Bring the check into another project

1. Copy `.chainguard/` to your repository root. If you have a configuration
   already, copy the `consent/` folder into it and merge the package and job
   from [ci.yaml](.chainguard/ci.yaml). For another CI system, you can take
   just [check.py](.chainguard/consent/check.py).
2. Store a reviewed synthetic contract separately from your export code.
   Use fictional values only. Keep the field names used by your own serializers.
3. Run your actual web and print exporters against that fixture, then put their
   JSON projections into a clean output directory as `web.json` and `print.json`.
   For other formats write a test adapter that keeps **all** public fields
   and repeated rows. Omitting part of a record in the adapter could hide a bug.
4. Pass both directories explicitly. For example, for a contract at
   `tests/demo/contract.json` and freshly generated files in `build/public`, run

```sh
python3 -I -B .chainguard/consent/check.py tests/demo --exports build/public
```

The included files are hand-authored snapshots. Checking only the fixed sample
shows that the checker runs. It cannot report a change in your app until your
test setup regenerates the exports using your code.

### Contract version 1

The top-level JSON object has `version` equal to 1 and a nonempty `people` array.
Each person contains `fields`, `web` and `print`. Here is one synthetic case.

```json
{
  "version": 1,
  "people": [
    {
      "fields": {"badge": "Pine", "session": "Clouds"},
      "web": {"grant": ["badge", "session"], "withdraw": ["badge", "session"]},
      "print": {"grant": ["badge", "session"], "withdraw": ["badge"]}
    }
  ]
}
```

The corresponding expected arrays are `[]` on the web and
`[{"session":"Clouds"}]` in print. A grant in this fixture defines the exact
fields the product promises to publish before a withdrawal. Optional fields
should be omitted from the grant if the requested output omits them.
Withdrawals are a subset of that surface's grants. Grant lists contain no
duplicates. Ungranted fields are private by default. A fully withdrawn row
disappears.

Each document uses UTF-8 JSON with unique object keys. A public row is a
nonempty flat object of nonblank strings. The check subtracts withdrawn field
names from each person's grants on each surface. It then counts complete
field/value combinations and compares those counts against each public array.
Record order and key order are immaterial. String values are exact. No
per-person ID or hidden join key is added to a public row.

### Interpreting reports

| Exit | Meaning |
| --- | --- |
| 0 | PASS for matching exports, or a visible SKIP in optional discovery mode |
| 1 | A difference in the published rows |
| 2 | A missing file, invalid contract, malformed JSON or invalid command |

With no arguments, the script looks for `consent-fixture/contract.json` and
`consent-fixture/fixed/`. If the directory is absent, discovery prints SKIP
and exits 0. Pass an explicit directory in a required CI job so deleting the
fixture fails the check.

Diagnostics print only the fixed file label, the object's opening line, a rule
and a repair hint. Missing rows point at line 1 because no source row exists.
The report stops listing details after 20 findings. It never needs to print
raw field names, field values or participant identifiers.

- `WITHDRAWN` means an excess row matches a complete pre-withdrawal projection.
- `EXCESS` means too many copies of an approved row.
- `FIELD` means a key no longer appears on any approved row for this surface.
- `MISMATCH` covers other differences, including incorrect joins.
- `SHAPE` means the row cannot be a flat publication record.

Rows with identical approved content are interchangeable. The check detects
a change in the count, but cannot identify the person behind an identical row.
It does not inspect rendered pages, print caches or embedded text for private
details, authenticate consent records, or establish legal compliance. Protect
the expected contract through independent review.

## What runs on a pull request

[Configuration reference](https://www.chainguard.dev/docs/chainguard/checks/configuration)
and [event instructions](https://www.wemakedevs.org/hackathons/checkmate).

The job requests Python 3.13 and no network access. The bundled tests always
run. Next, the job looks for a project-level `consent-fixture/` directory.
Without one, only this second step reports `SKIP`. To require your exports,
replace the second command with the explicit invocation above after your build.
Validate the merged file with `chainctl checks validate .`.

## Provenance

The original checker, hand-written examples, unit tests and Check configuration
predate Checkmate. The stale rows in the bad sample are deliberate. This
baseline demonstrates local results only. An AI coding agent led the design,
implementation, testing and documentation. [MIT license](LICENSE).
