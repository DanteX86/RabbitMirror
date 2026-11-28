# Phase one validation record

Augustus InfoSec Research Laboratory — November 28, 2026

## Scope

Repair the setup/type-check failures reported at RabbitMirror commit
`76d34e1ab5d91cc55b435894ffddf558a7110acc`, preserve timestamp provenance,
and produce a reproducible synthetic research baseline. The package remains
version 1.0.0 with unreleased changes; the YouTube parser identifies itself as
1.0.1. No package release or business filing is part of this change.

## Verified local results

Environment: Python 3.12.14. Exact installed dependency versions are recorded in
[evidence/python312-environment.json](evidence/python312-environment.json).

| Check | Result |
| --- | --- |
| `python -m pytest tests/ --cov=rabbitmirror --cov-report=xml --cov-report=term-missing -q` | 818 passed, 15 skipped; 81.44% configured coverage; existing 80% gate met |
| `mypy rabbitmirror/` | No issues in 40 source files under the existing mypy configuration |
| Black and isort checks | Passed for package and tests |
| Flake8 fatal-error check (`E9,F63,F7,F82`) | Zero findings |
| `bandit -r rabbitmirror/` | Zero findings; narrow documented annotations remain for intentional subprocess/allowlist/sentinel use |
| `python -m build` and `twine check dist/*` | Wheel and source distribution built; metadata checks passed |
| Installed-wheel smoke check outside source checkout | Real CLI help, parser/clustering/config imports, six database tables, TUI stylesheet, and Flask index template passed |
| Python 3.9 syntax parse | All package, test, and reproduction-script Python files parsed |
| `sphinx-build -b html docs/source docs/_build` | Succeeded with 93 legacy documentation warnings |
| Synthetic timestamp experiment | No event timestamps or date ranges change with processing clock after repair |

The baseline full suite initially could not collect because benchmark helpers
required undeclared matplotlib/psutil development dependencies. After making
those dependencies available, the unchanged baseline produced 44 failed,
683 passed, 16 skipped, and 6 errors. The principal test blockers were missing
synthetic HTML fixtures, missing web templates, and hard-coded Mac paths in CLI
integration tests. These are repaired without lowering the coverage threshold.

## Interpretation of the checks

The coverage percentage uses the repository's existing `.coveragerc`, which
omits several areas including database, web, TUI, and timeout code. Those areas
have separate real persistence, headless TUI, web request, and timeout tests;
the percentage must not be described as coverage of every repository module.

All fifteen skipped tests belong to the legacy database integration module,
which still imports an obsolete `DatabaseSession` API. The new database test
module exercises real SQLite persistence, expiry, replacement, JSON cache
behavior, and malicious legacy-pickle rejection without that skip mechanism.
The formerly skipped legacy timeout case now passes: fractional deadlines use an interval timer, and its regression requires interruption. Some inherited CLI
integration assertions accept usage errors; the new provenance tests instead
assert successful commands and the contents of real outputs.

Database SQL definitions were compared with the original source on SQLite and
PostgreSQL dialects: all six tables and thirty indexes are unchanged. No schema
migration is required by the typed mapping repair. Legacy pickle cache entries
are intentionally treated as misses and must be recomputed.

Local Python 3.9 syntax checking is not a substitute for running its dependency
set. The pull request's GitHub Actions jobs provide the runtime matrix checks.
CI now builds the actual Sphinx source directory rather than silently skipping
the documentation check. Its existing documentation warnings are not resolved
by this repair.

Cross-version CI exposed NumPy scalar typing differences, Redis 7's shared
sync/async response annotations, and Click 8.1's default mixed output capture.
Numeric reductions now produce explicit Python floats, Redis responses are
narrowed by their real shapes with database fallback, and the test fixture
captures stdout/stderr separately on both older and newer Click. Targeted
checks passed with NumPy 2.4.6, Redis 7.0.1/mypy 1.19.1, and Click 8.1.8 in
isolated dependency directories, as well as the recorded local environment.

The pytest configuration used the setup.cfg section name (`[tool:pytest]`)
inside `pytest.ini`, so bare pytest ignored its declared `testpaths = tests`
and collected standalone scripts and optional performance benchmarks. The
section is corrected to `[pytest]`, the effective 80% coverage gate is retained,
and the Tests workflow explicitly runs `tests/`, matching the contribution
guide and other workflows. Optional benchmarks remain available through an
explicit path; they are outside this phase's regression suite.

## Timeout follow-up

The final review exposed fractional deadlines being truncated to zero by the
legacy error-recovery wrapper. It now uses interval timers when available,
falls back to threads when signals are unavailable, executes a zero timeout
directly, and rejects negative values. Its regression now requires the expected
timeout instead of skipping when it fails. The related legacy/unified timeout
suites passed 70 tests without skips. A timed-out daemon worker may continue
running; this is an existing limitation of thread-based timeouts.

## Research evidence

See [Research note 001](timestamp-provenance.md), its before/after JSON evidence,
and `tools/check_timestamp_provenance.py`. Inputs are wholly synthetic.
Timestamp ordering across mixed timezones and daylight-saving boundaries is
not established by this maintenance phase; the existing wall-time field and
resolved UTC field have intentionally different meanings. No claim is made
about the validity of the separate behavioral-inference algorithms.
