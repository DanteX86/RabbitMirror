# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-26

Requires Python 3.11 or newer. Replace `analyze-suppression` with `activity-change`
and `detect-patterns` with `activity-counts` in the `rabbitmirror analyze` command
group. Both replacements describe recorded viewing. Earlier suppression and risk
scores are invalid. Preserve original sources and rerun affected analyses.

### Changed — 2026-12-26

- Generate QR codes with Segno. The standard installation no longer requires
  Pillow. PNG output retains the selected color, scale and error correction.

### Changed — 2026-12-24

- **Breaking:** Drop support for Python 3.9 and 3.10, which have reached end of
  life. The package now requires Python 3.11 or newer.
- Test and declare support for Python 3.13, 3.14 and 3.15.

### Fixed — 2026-12-24

- Stop sharing one SQLite connection between threads when the database is a
  file. Simultaneous reads could return wrong results or crash Python.
- Use UTC for record order and gaps in `activity-counts` and trend session counts
  when every record has it. Around clock changes, local time gave wrong rapid
  starts, back-to-back repeats and sessions.

### Fixed — 2026-12-23

- Read event times from the Takeout page layout, where the time is plain text at
  the end of each record. The parser looked only for a nested caption element, so
  records in that layout were excluded as `missing_timestamp`. Their two side
  cells are no longer counted as records. YouTube parser version is now 1.0.2.
- Stop counting community posts and Playables as video views. They are kept in
  `excluded_entries` with the reason `not_a_video`.
- Read video IDs only from video links. Post, Playables and channel links used to
  get an ID made from the first 11 characters of their address. YouTube parser
  version is now 1.0.3.
- Correct summer times in Takeout files that use winter time all year. Set your
  time zone with `--timezone` or `RABBITMIRROR_TIMEZONE`; without it, times are
  unchanged and a warning explains the problem.

### Removed — 2026-12-23

- **Breaking:** Remove `SuppressionIndex`, the `suppression_analysis` schema, and
  the suppression dashboard. The overall score compared two halves of the history
  split by record count, so it was 0 for even totals and slightly negative for odd
  ones. The parser never sets categories, so category scores were also 0. The
  dashboard read a field the analysis never produced, and `--threshold` and
  `--category-filter` had no effect. **Discard earlier suppression results.**
- `analyze analyze-suppression` now exits with an error naming its replacement.
- **Breaking:** Remove `AdversarialProfiler`, its risk score and confidence values,
  the `pattern_analysis` schema and the pattern dashboard. The score subtracted
  entropy measured in bits as if it could not exceed 1, so ordinary histories
  scored below zero. In synthetic tests, histories of replayed music scored higher
  than histories containing automated viewing, even with entropy rescaled.
  `--min-confidence` and `--pattern-types` had no effect, some short titles caused
  a crash, and the dashboard read a field the analysis never produced. **Discard
  earlier risk scores and confidence values.**
- `analyze detect-patterns` now exits with an error naming its replacement.
- Remove the TUI threshold inputs, which only affected the removed analysis.

### Added — 2026-12-23

- Report new interests, returning interests and recent bursts in `analyze
  fading-interests`, and summarize topics with too few views to interpret.
- Add `FadingInterests` and `analyze fading-interests` (draft), restoring the question
  behind the removed suppression index: what used to be regular and has faded? It
  compares two dated periods by count, share and weekly spread, separates regular
  viewing from short bursts, flags thin or incomplete data, and lists the records
  behind each finding. It does not explain why viewing changed.
- Add `ActivityChange` and `analyze activity-change`, which compare recorded
  viewing in two adjacent, equal-length periods and report when the history cannot
  support a comparison. Results describe recorded viewing, not suppression.
- Add `ActivityCounts` and `analyze activity-counts`, which count repeats, rapid
  starts, sessions and viewing times. Results have no score and are not evidence
  of automation or manipulation.

### Fixed — 2026-11-28

- Repair CI setup by selecting Ubuntu 24.04 for the supported Python matrix,
  quoting Python versions, updating setup/cache/artifact actions, installing
  the development dependencies actually used by the checks, and testing the
  public modules at their real import paths.
- Resolve the reported type errors with typed SQLAlchemy mappings, explicit
  optional Redis clients, correct parser registration, timeout queue/context
  types, and corrected CLI/TUI API calls. Database table and index definitions
  are preserved.
- Include parser/database subpackages, web templates/static files, and the TUI
  stylesheet in built distributions. Restore synthetic fixtures and web
  templates that were excluded by the broad HTML ignore rule. Replace
  developer-specific paths in TUI and CLI integration tests.
- YouTube parser version 1.0.1 preserves raw timestamps, parsing status,
  timezone evidence, UTC instants when established, and source precision.
  Missing or invalid timestamps never acquire the processing clock. Excluded
  records, counts, and warnings remain available in provenance exports.
- Keep the established local wall-time `timestamp` field for compatibility;
  global ordering across timezones/daylight-saving changes remains outside
  this repair. Date-only midnight representations are explicitly marked.
- Stop treating timestamp/title clock text as video-duration metadata.
- Make fractional legacy timeout deadlines interrupt correctly, preserve the
  platform/thread fallback, and require the regression to verify interruption.
- Fix SQLite expiration comparisons and replacement of existing cache keys.
  Cache payloads now use JSON only. Existing JSON and text entries remain
  compatible; legacy pickle entries are ignored and must be recomputed.
  Arbitrary Python objects are no longer accepted as cache values.
- Preserve complete parsing provenance alongside analysis outputs and tabular
  exports, and surface exclusions in CLI, TUI, and web workflows.

### Research evidence

- Add a public, synthetic timestamp fixture, before/after results with source
  hashes, and a reproduction runner. See
  [Research note 001](docs/research/timestamp-provenance.md).
- Add real SQLite persistence, safe-cache, parser boundary, export-provenance,
  and TUI workflow regressions. This maintenance work does not validate the
  separate behavioral inference algorithms or constitute a model benchmark.

## [1.0.0] - 2025-07-14

### Added
- **Core Analysis Engine**: Complete YouTube watch history analysis system
- **Adversarial Pattern Detection**: Identify algorithmic manipulation patterns
- **Content Clustering**: Group similar videos using DBSCAN clustering
- **Suppression Analysis**: Detect content suppression in recommendations
- **Profile Simulation**: Generate synthetic viewing profiles for testing
- **Temporal Analysis**: Track viewing patterns over time
- **Trend Analysis**: Analyze viewing trends with statistical metrics

### Data Processing
- **Multi-format Parser**: Parse YouTube's exported watch history HTML
- **Batch Processing**: Process multiple history files simultaneously
- **Export Formats**: Support for JSON, CSV, YAML, and Excel formats
- **Schema Validation**: Comprehensive data validation with JSON schemas
- **Error Recovery**: Robust error handling and recovery mechanisms

### CLI Interface
- **Command Groups**: Organized commands for process, analyze, report, utils, config
- **Interactive Help**: Comprehensive help system with examples
- **Shell Completion**: Auto-completion for bash, zsh, and fish
- **Configuration Management**: Persistent configuration system
- **Progress Tracking**: Visual progress bars for long operations

### Reporting & Visualization
- **Dashboard Generator**: Create interactive HTML dashboards
- **Report Generator**: Generate detailed analysis reports
- **Multiple Themes**: Light and dark themes for reports
- **QR Code Generation**: Create QR codes for sharing results
- **Export Options**: HTML, PDF, and Markdown report formats

### Web Interface
- **Flask Application**: Web-based interface for analysis
- **Interactive Dashboards**: Real-time data visualization
- **File Upload**: Web-based file upload and processing
- **API Endpoints**: RESTful API for programmatic access

### Development & Quality
- **Comprehensive Testing**: 523 test cases with 80% coverage
- **Type Annotations**: Full mypy type checking support
- **Code Quality**: Flake8, black, isort integration
- **Security**: Bandit security scanning
- **Documentation**: Complete API documentation and examples
- **CI/CD Ready**: GitHub Actions workflow configurations

### Dependencies
- **Core**: pandas, scikit-learn, numpy, scipy
- **CLI**: click, click-aliases, loguru
- **Web**: flask, flask-wtf, jinja2
- **Export**: openpyxl, pyyaml, plotly, qrcode
- **Parsing**: beautifulsoup4, lxml, jsonschema

### Performance
- **Optimized Algorithms**: Efficient clustering and pattern detection
- **Memory Management**: Streaming data processing for large files
- **Caching**: Smart caching for repeated operations
- **Parallel Processing**: Multi-threaded analysis where applicable

### Security
- **Privacy-First**: All processing happens locally
- **No Data Collection**: No telemetry or data collection
- **Secure Defaults**: Secure configuration defaults
- **Input Validation**: Comprehensive input validation and sanitization

### Platforms
- **Cross-Platform**: Works on Windows, macOS, and Linux
- **Python Versions**: Supports Python 3.9 through 3.13
- **Architecture**: Supports both x86_64 and ARM64 architectures

### Documentation
- **User Guide**: Complete installation and usage guide
- **API Reference**: Detailed API documentation
- **Examples**: Multiple usage examples and tutorials
- **Troubleshooting**: Common issues and solutions
- **Contributing**: Guidelines for contributors

### Initial Release Notes
This is the initial public release of RabbitMirror, representing months of development and testing. The tool has been designed from the ground up to be:

- **Privacy-focused**: All analysis happens locally on your machine
- **Comprehensive**: Deep analysis of viewing patterns and algorithmic influence
- **User-friendly**: Easy-to-use CLI with extensive help and documentation
- **Extensible**: Modular design for easy customization and extension
- **Production-ready**: Robust error handling, logging, and configuration management

The project aims to provide transparency into how YouTube's algorithm shapes viewing behavior and to give users tools to understand their own digital consumption patterns.

## [Unreleased]

### Planned Features
- **Advanced Visualizations**: More chart types and interactive plots
- **Machine Learning Models**: Predictive modeling for viewing behavior
- **Social Features**: Compare profiles with friends (privacy-preserving)
- **Browser Extensions**: Direct integration with YouTube
- **Mobile App**: Companion mobile application
- **Docker Support**: Containerized deployment options
- **Cloud Deployment**: Options for cloud-based analysis

### Known Issues
- Minor style inconsistencies in some output formats
- Template files for custom reports not yet implemented
- Web interface requires additional styling improvements

### Contributing
We welcome contributions! Please see our [Contributing Guide](CONTRIBUTING.md) for details on:
- How to report bugs
- How to suggest features
- How to submit pull requests
- Code style guidelines
- Testing requirements

### License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
