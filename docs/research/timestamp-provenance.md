# Research note 001: timestamp provenance and reproducibility

**Augustus InfoSec Research Laboratory — November 28, 2026**

This note extends the preliminary November 27 helper-level checks to a public,
synthetic HTML fixture and the full YouTube parsing path. It documents a parser
repair and its observed effects on timestamps, counts, and date ranges. It is
not a model benchmark or an evaluation of real viewing behavior.

## Finding and repair

At baseline commit
[`76d34e1ab5d91cc55b435894ffddf558a7110acc`](https://github.com/DanteX86/RabbitMirror/commit/76d34e1ab5d91cc55b435894ffddf558a7110acc),
the YouTube parser replaced missing or unsupported event timestamps with the
processing clock. Its timestamp helper also discarded three-letter timezone
suffixes. As a result, processing the same source at a different time changed
some claimed event times and the reported date range.

The repaired YouTube parser, identified as parser version `1.0.1`, never uses the
processing clock as an event timestamp. It preserves the timestamp text,
describes its parsing status and timezone evidence, and retains records that
cannot supply a usable date separately. The legacy `HistoryParser` conversion
and fallback paths use the same timestamp rules.

A related metadata defect was observed in the same code: a regular expression
treated a clock such as `2:30` inside a timestamp as a video duration. Duration
extraction now requires an explicitly marked `.duration`, `.video-duration`, or
`data-duration` element. A title or event clock alone does not establish a
video's duration.

## Output contract

| Field | Meaning |
| --- | --- |
| `timestamp` | Existing local wall-time ISO representation. It is not a normalized global instant. |
| `timestamp_raw` | Text extracted from the source timestamp element; `null` if the element is absent. HTML text extraction may normalize whitespace. Preserve the source file for byte-level evidence. |
| `timestamp_status` | `parsed`, `missing`, or `invalid`. Empty text and the explicit `Unknown` marker are missing. |
| `timestamp_timezone` | The source suffix or offset when present, including unresolved abbreviations such as `PST` or `CST`. |
| `timestamp_timezone_status` | `explicit_offset`, `resolved_by_setting`, `unresolved_abbreviation`, or `unspecified`. |
| `timestamp_utc` | UTC ISO instant only when the source supplies a numeric offset or UTC/GMT/Z; otherwise `null`. |
| `timestamp_precision` | `date`, `minute`, `second`, or `subsecond` for parsed values. |

The parser keeps the established local wall-time field to avoid silently
changing the meaning of existing hourly and daily analyses. Numeric offsets and
UTC/GMT/Z now receive a separate resolved UTC value. Other abbreviations are
retained without guessing a geographic timezone. For example, `PST` is no
longer silently erased, but this repair does not assume that every export using
that abbreviation came from North America.

Records with missing or invalid timestamps are retained in
`ParserResult.excluded_entries`, with `timestamp: null` and an
`exclusion_reason` of `missing_timestamp` or `invalid_timestamp`. They do not
enter `result.entries`, whose consumers require parseable timestamp strings.
The counts remain reconciled: `total_entries` includes all source entries;
`successful_entries` counts the primary entries; `failed_entries` includes the
timestamp exclusions and other parse failures. Warnings describe exclusions
and unresolved offsets. With `skip_invalid_entries=False`, a missing or invalid
event time raises a parsing error instead of being skipped.

Since YouTube parser 1.0.3, users can set their own time zone with `--timezone`
or `RABBITMIRROR_TIMEZONE`. That zone's abbreviations are then taken literally,
`timestamp_utc` is filled in, and `timestamp` is the wall time in that zone.
This was added after one real export proved to use UTC-5 all year. Whether every
Takeout export does so is not known, so nothing is converted by default.

Also since 1.0.3, exclusions include community posts and
Playables, marked `not_a_video`. They never raise an error.

The legacy `_parse_with_fallback()` method still returns a list; its excluded
records are available on `HistoryParser.excluded_entries`. Direct private
conversion helpers return `None` for a missing timestamp and raise
`InvalidFormatError` for an invalid format.

## Controlled observation

The fixture [`tests/fixtures/timestamp_provenance.html`](../../tests/fixtures/timestamp_provenance.html)
contains **11 wholly synthetic records**: a naive timestamp, PST, numeric ISO
offset, ISO Z, GMT, a numeric display-format offset, CST, an absent timestamp
element, blank text, an `Unknown` marker, and malformed text. No personal
history was used.

Fixture SHA-256:

```text
e474c5c118a7e86c2cbb58c7a68b10bbfb017721b0531ba1b3b182e9d78aaa90
```

Both source versions were executed with Python **3.12.14**, using two controlled
processing clocks: `2026-01-01T10:00:00` and `2026-01-02T11:00:00`. The historical
source used for comparison was previously verified against GitHub blob hashes
at the baseline commit. The reproduction runner also records SHA-256 hashes of
the parser source files it actually imports.

The complete synthetic observations are checked in alongside this note:

- [Baseline observations](evidence/timestamp-provenance-baseline.json)
- [Repaired observations](evidence/timestamp-provenance-repaired.json)

The baseline JSON's source hashes were verified against the three parser files
at commit `76d34e1ab5d91cc55b435894ffddf558a7110acc`; the repaired JSON's hashes
were verified against the repaired files. Both records also include the
reproduction harness and fixture hashes. The records contain no local machine
paths or personal viewing data.

| Observation | Baseline | Repaired parser |
| --- | --- | --- |
| Source records | 11 | 11 |
| Primary entries | 11 | 7 |
| Missing/invalid records retained separately | 0 | 4 |
| Event timestamps changed solely by processing clock | 7 | 0 |
| Date range changed solely by processing clock | Yes | No |
| Duration fields inferred from event clock text | 7 | 0 |

The seven baseline timestamps that changed belonged to the numeric ISO offset,
ISO Z, numeric display-format offset, absent, blank, `Unknown`, and malformed
cases. The repaired parser correctly parses the first three and excludes the
last four while retaining their raw evidence.

The downstream effect measured here is concrete: the baseline assigned seven
records to January 1, 2026 in the first run and to January 2, 2026 in the second.
Its reported maximum date changed accordingly. The repaired output puts all
seven dated records on December 15, 2023 and retains four undated/invalid
records outside that date distribution. Its local wall-time range is stable
at `2023-12-15T14:30:45` through `2023-12-15T22:30:45`.

The explicit `2023-12-15T14:30:45-08:00` and `2023-12-15T22:30:45Z` inputs resolve
to the same `timestamp_utc`: `2023-12-15T22:30:45+00:00`.

## Reproduce

From a development environment with RabbitMirror's dependencies installed:

```bash
python tools/check_timestamp_provenance.py --output timestamp-provenance.json
python -m pytest -o addopts='' tests/test_timestamp_provenance.py
```

The runner uses the checked-in synthetic fixture, imports the current source,
and compares the two controlled-clock runs. A repaired run reports identical
primary entries, excluded records, and date ranges, with an empty list of
changed event times. Execution timing is deliberately excluded from the
comparison because it is processing metadata, not event evidence.

For comparison with a trusted historical checkout, pass its directory:

```bash
python tools/check_timestamp_provenance.py --source-root /path/to/baseline-checkout --output baseline-provenance.json
```

That option imports code from the selected source tree. The JSON output records
the fixture hash, source-file hashes, Python version, both complete record
sets, date ranges, counts, warnings, and the comparison. It contains synthetic
data only.

Regression tests cover the public HTML path, both clocks, raw evidence and
exclusion reasons, strict mode, the legacy fallback, equivalent explicit
offsets, unresolved abbreviations, malformed dates/offsets, source precision,
and duration extraction. Additional boundaries include entirely undated input,
date-only timestamps carrying UTC/GMT/zero-offset suffixes, fractional seconds
of one through six digits, and UTC conversions outside the supported datetime
range. Compact offsets and fractions are normalized before conversion so the
accepted format does not depend on newer `fromisoformat` extensions. The five
parser test modules run together passed **55 tests** in the local Python
3.12.14 environment. This count concerns the
parser-focused checks; repository-wide validation is reported separately.

## Interpretation limits

The existing analysis engines still consume local wall-time `timestamp`
values. Their ordering, intervals, session boundaries, and hour-of-day results
are not established as correct across timezone changes or daylight-saving
transitions. Use `timestamp_utc` for an absolute-time comparison only where it
is present; do not merge unresolved values into that timeline by assuming the
host's timezone. `ParserResult.date_range` describes local wall-time bounds.

Date-only inputs retain the existing midnight representation with
`timestamp_precision: date` and a warning. Midnight is not an observed time of
day, and such values cannot support sub-day conclusions. Month-name formats
remain the existing English Takeout formats supported by the parser. The
synthetic corpus is a focused regression set, not an estimate of defect rates
across all Takeout exports.

The measured downstream results are timestamp assignment, calendar-date
counts, parser date ranges, and accidental duration metadata. This work does
not establish the validity of the separate profiling, suppression, or other
behavioral inference algorithms. Netflix and Spotify timestamp policies are
outside this YouTube repair.
