# RabbitMirror

**YouTube watch-history analysis for digital investigations**

**Author and maintainer:** Robert J. Ritter ([DanteX86](https://github.com/DanteX86)) | [LinkedIn](https://www.linkedin.com/in/robert-ritter-b74793166/)  
**Professional role:** Cybersecurity Researcher & Technical Educator  
**Research focus:** Malware Analysis | OSINT | AI-Assisted Research  
**Independent research imprint:** Augustus InfoSec Research Laboratory

[![Tests](https://github.com/DanteX86/RabbitMirror/actions/workflows/test.yml/badge.svg)](https://github.com/DanteX86/RabbitMirror/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

RabbitMirror is a Python project for examining YouTube watch-history exports. It parses recorded activity, groups similar video titles, summarizes viewing patterns, and exports results for review. The repository includes command-line, terminal, and web interface components for exploring those records.

## Project status and evidence limits

RabbitMirror is maintained as an independent research project. Its source, tests, and historical validation reports document the implementation and recorded development work. This README does not establish current test results or independently validated detection accuracy.

Watch history records observed activity. It does not by itself establish why a recommendation appeared, whether content was intentionally suppressed, or how YouTube's internal recommendation system made a decision. Changes in the records can have several explanations, including viewing choices, available content, and incomplete exports.

- **Activity counts are not evidence of manipulation.** The earlier `AdversarialProfiler` risk score was removed because it fell below zero for ordinary histories and ranked people replaying music above histories containing automated viewing; discard its scores and confidence values. The [activity counts](rabbitmirror/activity_counts.py) that replace it are plain counts with no score.
- **Watch history cannot show suppression.** The earlier suppression score was removed because it stayed at or near zero whatever the history contained; discard any results from it. The [activity comparison](rabbitmirror/activity_change.py) that replaces it describes changes in recorded viewing, not their cause.
- **Review timestamp provenance before temporal analysis.** The [YouTube parser](rabbitmirror/parsers/youtube_parser.py) preserves missing/invalid timestamps as excluded evidence rather than substituting the current time. Its established `timestamp` field is local wall time; `timestamp_utc` is populated only for resolved offsets. See the [reproducibility research note](docs/research/timestamp-provenance.md) before comparing times across zones.

Use findings to formulate and test research questions, with the source data, method, and limitations documented alongside the result.

## Origin and independence

RabbitMirror began as a proof of concept: an independent attempt to imagine how a platform might read a person's viewing history, built so that viewers can inspect and question that kind of reading. It is based on the author's own design and does not reproduce or describe any internal Google or YouTube tool.

RabbitMirror is not affiliated with, sponsored by, or endorsed by Google or YouTube. Google and YouTube are trademarks of Google LLC and are named here only to identify the export files the project reads.

## 🎯 Why RabbitMirror?

- **🔍 Transparency**: Explore recorded viewing activity with inspectable methods
- **🛡️ Local Analysis**: Work with your own exported history files
- **📊 Comprehensive**: Multiple analysis types from clustering to activity counts and comparisons
- **🚀 Easy to Use**: Simple CLI interface with powerful features
- **🧪 Research Workflow**: Support exploratory analysis with explicit evidence limits
- **📈 Actionable Insights**: Get clear, actionable information about your viewing patterns

## ✨ Features

### 🔍 **Core Analysis Capabilities**
- **Activity Counts**: Count repeats, rapid starts, sessions, and viewing times
- **Content Clustering**: Group similar videos and discover viewing themes
- **Activity Change**: Compare recorded viewing in two adjacent periods
- **Profile Simulation**: Generate synthetic viewing profiles for testing
- **Temporal Analysis**: Track viewing patterns over time

### 📊 **Data Processing**
- **Multiple Export Formats**: JSON, CSV, YAML, Excel
- **Batch Processing**: Process multiple history files simultaneously
- **Flexible Parsing**: Handle YouTube's exported watch history format
- **Progress Tracking**: Visual progress bars for long operations

### 📋 **Reporting & Visualization**
- **Customizable Reports**: Generate detailed analysis reports
- **Multiple Themes**: Light and dark report themes
- **Export Options**: HTML, PDF, and Markdown reports
- **QR Code Generation**: Create QR codes for sharing results

## 🚀 Quick Start

### Prerequisites
- Python 3.11 or higher
- pip package manager

### Installation

For current research, install from GitHub and record the commit SHA alongside your results.

### 🎯 Choose Your Interface

RabbitMirror offers two ways to interact with the tool:

#### 🖥️ Terminal User Interface (TUI) - **Recommended for beginners**
```bash
# Launch the modern, interactive TUI
rabbitmirror tui

# Or with light theme
rabbitmirror tui --theme light
```

#### 💻 Command Line Interface (CLI) - **For advanced users and automation**
```bash
# Traditional CLI commands
rabbitmirror analyze activity-counts your-history.html --output results.json
```

📖 **See [TUI Guide](TUI_GUIDE.md) for detailed TUI documentation**

#### Quick Installation
```bash
# Install from the default branch
pip install git+https://github.com/DanteX86/RabbitMirror.git

# Historical release only (July 2025)
pip install git+https://github.com/DanteX86/RabbitMirror.git@v1.0.0
```

#### Historical downloads for reproducing earlier work

1. Go to the [July 2025 release](https://github.com/DanteX86/RabbitMirror/releases/tag/v1.0.0). Its files predate the current evidence safeguards.
2. Download either:
   - `rabbitmirror-1.0.0-py3-none-any.whl`
   - `rabbitmirror-1.0.0.tar.gz` (source)

3. Install the downloaded file:
```bash
# Install wheel file
pip install rabbitmirror-1.0.0-py3-none-any.whl

# Or install source distribution
pip install rabbitmirror-1.0.0.tar.gz
```

#### Development Installation

For development or to get the latest changes:

```bash
# Clone the repository
git clone https://github.com/DanteX86/RabbitMirror.git
cd RabbitMirror

# Install in development mode
pip install -e .

# Or install with development dependencies
pip install -e .[dev]
```

### Getting Your YouTube Watch History

1. Go to [Google Takeout](https://takeout.google.com/)
2. Select "YouTube and YouTube Music"
3. Choose "history" > "watch-history.html"
4. Download and extract the file

## 📖 Usage

### Basic Commands

#### Parse Watch History
```bash
rabbitmirror process parse your-watch-history.html --output parsed_data.json
```

#### Analyze Content Clusters
```bash
rabbitmirror analyze cluster your-watch-history.html --output clusters.json --visualization
```

#### Count Recorded Activity
```bash
rabbitmirror analyze activity-counts your-watch-history.html --output activity-counts.json
```

#### Compare Recorded Activity
```bash
rabbitmirror analyze activity-change your-watch-history.html --period 30 --output activity-change.json
```

#### Generate Profile Simulation
```bash
rabbitmirror analyze simulate your-watch-history.html --duration 30 --output simulated_profile.json
```

### Timestamp provenance

Parsing JSON/YAML outputs retain `entries`, `excluded_entries`, and `metadata`.
Missing or invalid event times are excluded from timestamp-dependent analysis,
while their original text and exclusion reasons remain available for review.
Community posts and Playables are excluded as `not_a_video`, because Takeout
lists them with the videos.
CSV/Excel parsing exports and direct analysis files have a neighboring
`.provenance.json` file containing the complete parsing evidence. Keep that
companion file with the analysis result. The TUI report and web analysis page
also provide provenance exports.

`timestamp` remains a local wall-time value for compatibility. Explicit numeric
offsets and UTC/GMT/Z also produce `timestamp_utc`; abbreviations such as PST/CST
remain unresolved unless you set your time zone. Date-only values are marked as date precision. These fields
do not establish that existing analysis engines handle timezone changes or
daylight-saving boundaries correctly.

Some Takeout files use winter time all year: every record says `EST`, and summer
times are an hour early. Set your time zone to correct them:

```bash
rabbitmirror --timezone America/New_York process parse watch-history.html
```

`RABBITMIRROR_TIMEZONE` does the same, and also works for the web interface.
Labels are then taken literally (`EST` is always UTC-5) and converted to local
time. `timestamp_raw` keeps the original text. Records from a stay in another
time zone are still shown in the zone you set.

The [timestamp research note](docs/research/timestamp-provenance.md) includes
the synthetic before/after evidence and reproduction commands. No personal
watch history is included in the fixtures.

### Source evidence in HTML reports

New parsing exports include `metadata.source_sha256` and `file_size` from the same
bytes used for decoding. A digest identifies a byte sequence. It cannot prove
authorship, completeness, or that the file came directly from a platform.

Pass the parsing JSON or YAML directly to the template renderer. For a new CLI
CSV, Excel or analysis export, supply its matching companion explicitly.

```sh
rabbitmirror report generate-report parsed.json template.html report.html
rabbitmirror report generate-report events.csv template.html summary.html --provenance events.provenance.json
```

The renderer adds a source summary even when the template only shows accepted
entries. Detected records equal accepted entries plus retained exclusions plus
other parse failures. Counts refer to records detected in this file. They cannot
account for events omitted before export. Legacy parsing exports without a
source digest show it as unavailable.

Keep the original, output and companion together in a separate directory per run.
The companion contains private history. The automatic summary omits raw rows,
but a custom template can still expose sensitive data. Review reports before sharing.
The CLI checks the output bytes against the companion’s `artifact_sha256`.
Two different sources can produce identical output bytes, so also compare
`source_sha256` with the original file. A matching digest does not authenticate
the companion. Older unbound companions can be used directly as parsing JSON,
or regenerated from the original. Without explicit evidence, ordinary tabular
reports have no source summary.

CLI parsing and analysis exports stage files privately and reject destinations
that alias the input. On POSIX the new files are owner-only. If the final rename fails,
RabbitMirror attempts to restore the previous companion. Two file replacements
cannot guarantee recovery after a crash or concurrent writes. Use a fresh directory
for each run and distinct names for each output format. A second export with
the same stem can replace the first companion. For HTML reports, conflicting or
incomplete parser evidence stops rendering. Ordinary reports without evidence
markers still render without a source summary.

Reproduce the omission and companion checks with
`python -m pytest -o addopts= tests/test_source_evidence.py`.

### Advanced Usage

#### Batch Processing
Process multiple history files in a directory:
```bash
python run.py process batch-process ./history_files/ --output-dir ./processed/ --recursive
```

#### Generate Reports
```bash
python run.py report generate-report data.json template.html report.html --format html --theme dark
```

### Command Groups

- **`process`**: Data processing commands (parse, batch-process)
- **`analyze`**: Analysis commands (cluster, activity-counts, activity-change, fading-interests, simulate)
- **`report`**: Report generation commands (generate-report)
- **`utils`**: Utility commands
- **`config`**: Configuration commands

## 📚 ReadMe (rdme) CLI Integration

This project includes Makefile targets to work with the ReadMe CLI.

Setup
- Install ReadMe CLI: npm install -g rdme
- Copy env template: cp .env.example .env
- Edit .env to set:
  - README_API_KEY={{README_API_KEY}}
  - README_DEFINITION_ID={{README_DEFINITION_ID}}
  - OPENAPI_PATH=openapi.yaml (or your spec path)

Common commands
```bash
# Authenticate with ReadMe
make rdme-login

# Validate/dry-run your OpenAPI import (does not push changes)
make rdme-openapi-preview OPENAPI_PATH=path/to/openapi.yaml

# Push your OpenAPI spec to ReadMe
make rdme-openapi OPENAPI_PATH=path/to/openapi.yaml

# Edit a specific doc page by slug in your browser
make rdme-doc-edit DOC=your-doc-slug
```

Notes
- The Makefile automatically loads variables from .env if it exists; .env is gitignored.
- OPENAPI_PATH can be overridden per command as shown.

## 🔧 Configuration

### Configuration Management

RabbitMirror includes a built-in configuration system to manage persistent settings:

#### Set Configuration Values
```bash
# Set local configuration (project-specific)
python run.py config set api_key "your-api-key"
python run.py config set default_output_format "json"

# Set global configuration (user-wide)
python run.py config set default_theme "dark" --global
python run.py config set analysis_threshold "0.7" --global
```

#### Get Configuration Values
```bash
# Get local configuration
python run.py config get api_key

# Get global configuration
python run.py config get default_theme --global
```

#### List All Configuration
```bash
# List all configuration (text format)
python run.py config list

# List in JSON format
python run.py config list --format json

# List in YAML format
python run.py config list --format yaml
```

### Output Formats
RabbitMirror supports multiple output formats:
- **JSON**: Default format, preserves all data structure
- **CSV**: Tabular format for spreadsheet analysis
- **YAML**: Human-readable configuration format
- **Excel**: Spreadsheet format with multiple sheets

### Analysis Parameters

#### Clustering Parameters
- `--eps`: DBSCAN epsilon parameter (default: 0.3)
- `--min-samples`: Minimum samples for cluster formation (default: 5)

#### Activity Count Parameters
- `--rapid-minutes`: Count a view as rapid when it starts within this many minutes of the last (default: 5)
- `--session-gap`: Start a new session after a gap longer than this many minutes (default: 30)

#### Activity Change Parameters
- `--period`: Length in days of each compared period (default: 30)

## 🛠️ Troubleshooting

### Common Issues

#### ModuleNotFoundError: No module named 'sklearn'

If you encounter this error when running tests or the application:

1. **Ensure you're in the virtual environment:**
   ```bash
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Install or reinstall dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run tests with virtual environment:**
   ```bash
   source venv/bin/activate && make test
   ```

#### Python Version Compatibility

RabbitMirror requires Python 3.11 or higher. Check your Python version:
```bash
python --version
```

If you're using an older version, please upgrade Python or use a virtual environment with the correct version.

#### Virtual Environment Issues

If you're having issues with the virtual environment:

1. **Recreate the virtual environment:**
   ```bash
   rm -rf venv
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Verify the virtual environment is active:**
   ```bash
   which python  # Should show path to venv/bin/python
   ```

## 📁 Project Structure

```
RabbitMirror/
├── rabbitmirror/                 # Core package
│   ├── cli.py                   # Command-line interface
│   ├── parser.py                # HTML parsing logic
│   ├── cluster_engine.py        # Video clustering algorithms
│   ├── activity_counts.py       # Plain activity counts
│   ├── activity_change.py       # Recorded activity comparison
│   ├── profile_simulator.py     # Profile simulation
│   ├── report_generator.py      # Report generation
│   ├── export_formatter.py      # Data export utilities
│   ├── qr_generator.py          # QR code generation
│   ├── config_manager.py        # Configuration management
│   └── symbolic_logger.py       # Logging utilities
├── data/                        # Input data directory
├── exports/                     # Output data directory
├── logs/                        # Application logs
├── reports/                     # Generated reports
├── venv/                        # Virtual environment
├── requirements.txt             # Python dependencies
├── run.py                       # Main entry point
└── README.md                    # This file
```

## 🔍 Analysis Types

### 1. **Activity Counts**
Counts features of recorded viewing:
- Repeat views, and repeats back to back
- Views that start soon after the previous one
- Sessions, and the largest session
- Views by hour and by weekday

Ordinary habits such as replaying music can produce any of these counts. They do not show automation, manipulation, or why a video was recommended.

### 2. **Content Clustering**
Groups similar videos based on:
- Title similarity
- Temporal patterns
- Viewing frequency
- Content categories

### 3. **Activity Change**
Compares the last `--period` days of the history with the same number of days before them:
- Change in the number of recorded views
- Change in each channel's share of records that name a channel

If the history is too short, or the earlier period is empty, the result says so and reports no change. A difference describes what was recorded as watched. It does not show that content was suppressed.

### 4. **Profile Simulation**
Generates synthetic profiles for:
- Algorithm testing
- Privacy-preserving analysis
- Comparative studies
- Research purposes

## 📊 Sample Output

These examples are illustrative, not measured findings. Check the output of your installed version for its current schema and interpret heuristic scores using the evidence limits above.

### Cluster Analysis
```json
{
  "clusters": [
    {
      "id": 0,
      "size": 25,
      "dominant_theme": "Machine Learning",
      "videos": ["video1", "video2", "..."],
      "characteristics": {
        "avg_watch_time": "15:30",
        "peak_hours": ["19:00", "21:00"],
        "common_keywords": ["python", "neural", "networks"]
      }
    }
  ]
}
```

### Activity Counts
Selected fields, with made-up numbers:
```json
{
  "records": 120,
  "unique_videos": 104,
  "repeat_views": 16,
  "back_to_back_repeats": 2,
  "rapid_starts": 31,
  "sessions": 22
}
```

## 🛠️ Development

### Maintenance: update target and update CLI
- Make target: run repository maintenance (upgrade deps, format, lint, quick tests)
  - make update
- User-level CLI shortcut: update
  - No args: runs make update in the current Git repo
  - With paths: opens files/dirs in your $EDITOR (falls back to VS Code or TextEdit on macOS)
  - Examples:
    - update
    - update README.md DEVELOPMENT.md

### Setting Up Development Environment

1. **Fork and clone the repository**
2. **Create a development branch:**
```bash
git checkout -b feature/your-feature-name
```

3. **Install development dependencies:**
```bash
pip install -e .
```

4. **Run tests:**
```bash
pytest tests/
```

### Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Ensure all tests pass
6. Submit a pull request

### Code Style
- Follow PEP 8 guidelines
- Use type hints where appropriate
- Add docstrings to all functions and classes
- Maintain test coverage above 80%

## 🔒 Privacy & Security

RabbitMirror's analysis workflow operates on history files you provide. For local use, keep those files and generated reports on your device. Access to data depends on the workflow you choose, including any web deployment, external integration, or sharing of reports.

Review exported material before publishing it, and use the [security policy](SECURITY.md) for reporting software vulnerabilities.

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🤝 Support

- **Issues**: Report bugs and request features on [GitHub Issues](https://github.com/DanteX86/RabbitMirror/issues)
- **Documentation**: See the [installation guide](INSTALLATION.md), [TUI guide](TUI_GUIDE.md), and [web interface guide](WEB_INTERFACE.md)
- **Contributing**: See [CONTRIBUTING.md](CONTRIBUTING.md)
- **Maintainer**: Robert J. Ritter ([DanteX86](https://github.com/DanteX86))

## 🎯 Roadmap

### Upcoming Features
- [ ] Web-based dashboard
- [ ] Real-time analysis capabilities
- [ ] Machine learning model improvements
- [ ] Multi-platform support (Netflix, Spotify, etc.)
- [ ] Advanced visualization tools
- [ ] API for third-party integrations

### Recently Added
- ✅ Batch processing capabilities
- ✅ Multiple export formats
- ✅ Progress tracking
- ✅ Comprehensive CLI interface

## 🏆 Acknowledgments

- Thanks to all contributors who have helped improve RabbitMirror
- Inspired by the need for transparent algorithm analysis
- Built with Python and open-source libraries

## 📈 Examples

### Complete Analysis Workflow

```bash
# 1. Parse your watch history
python run.py process parse watch-history.html --output parsed.json

# 2. Analyze clusters
python run.py analyze cluster watch-history.html --output clusters.json

# 3. Count recorded activity
python run.py analyze activity-counts watch-history.html --output activity-counts.json

# 4. Compare recorded activity
python run.py analyze activity-change watch-history.html --output activity-change.json

# 5. Generate comprehensive report
python run.py report generate-report parsed.json template.html report.html
```

### Scripted Analysis
```bash
#!/bin/bash
# Complete analysis pipeline
HISTORY_FILE="watch-history.html"
OUTPUT_DIR="analysis_results"

mkdir -p $OUTPUT_DIR

python run.py process parse $HISTORY_FILE --output $OUTPUT_DIR/parsed.json
python run.py analyze cluster $HISTORY_FILE --output $OUTPUT_DIR/clusters.json
python run.py analyze activity-counts $HISTORY_FILE --output $OUTPUT_DIR/activity-counts.json
python run.py analyze activity-change $HISTORY_FILE --output $OUTPUT_DIR/activity-change.json

echo "Analysis complete! Results saved to $OUTPUT_DIR/"
```

---

**Maintained by Robert J. Ritter ([DanteX86](https://github.com/DanteX86)), with thanks to the project's contributors.**

*Empowering users with insights into their digital consumption patterns*
