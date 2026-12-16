# RabbitMirror

**YouTube watch-history analysis for digital investigations**

**Author and maintainer:** Robert J. Ritter ([DanteX86](https://github.com/DanteX86)) | [LinkedIn](https://www.linkedin.com/in/robert-ritter-b74793166/)  
**Professional role:** Cybersecurity Researcher & Technical Educator  
**Research focus:** Malware Analysis | OSINT | AI-Assisted Research  
**Independent research imprint:** Augustus InfoSec Research Laboratory

[![Tests](https://github.com/DanteX86/RabbitMirror/actions/workflows/test.yml/badge.svg)](https://github.com/DanteX86/RabbitMirror/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/rabbitmirror.svg)](https://pypi.org/project/rabbitmirror/)

RabbitMirror is a Python project for examining YouTube watch-history exports. It parses recorded activity, groups similar video titles, summarizes viewing patterns, and exports results for review. The repository includes command-line, terminal, and web interface components for exploring those records.

## Project status and evidence limits

RabbitMirror is maintained as an independent research project. Its source, tests, and historical validation reports document the implementation and recorded development work. This README does not establish current test results or independently validated detection accuracy.

Watch history records observed activity. It does not by itself establish why a recommendation appeared, whether content was intentionally suppressed, or how YouTube's internal recommendation system made a decision. Changes in the records can have several explanations, including viewing choices, available content, and incomplete exports.

- **Pattern labels are exploratory.** Outputs from `AdversarialProfiler` and `SuppressionIndex` are heuristic indicators for further investigation. A field named `confidence` is not a calibrated probability of manipulation.
- **Suppression analysis has implementation limits.** The current [suppression module](rabbitmirror/suppression_index.py) splits ordered entries in half for comparison; its temporal-pattern method is a placeholder that returns an empty result.
- **Review timestamp provenance before temporal analysis.** The [YouTube parser](rabbitmirror/parsers/youtube_parser.py) preserves missing/invalid timestamps as excluded evidence rather than substituting the current time. Its established `timestamp` field is local wall time; `timestamp_utc` is populated only for resolved offsets. See the [reproducibility research note](docs/research/timestamp-provenance.md) before comparing times across zones.

Use findings to formulate and test research questions, with the source data, method, and limitations documented alongside the result.

## 🎯 Why RabbitMirror?

- **🔍 Transparency**: Explore recorded viewing activity with inspectable methods
- **🛡️ Local Analysis**: Work with your own exported history files
- **📊 Comprehensive**: Multiple analysis types from basic clustering to advanced pattern detection
- **🚀 Easy to Use**: Simple CLI interface with powerful features
- **🧪 Research Workflow**: Support exploratory analysis with explicit evidence limits
- **📈 Actionable Insights**: Get clear, actionable information about your viewing patterns

## ✨ Features

### 🔍 **Core Analysis Capabilities**
- **Pattern Detection**: Flag repetition, unusual sequences, and other heuristic patterns for review
- **Content Clustering**: Group similar videos and discover viewing themes
- **Suppression Analysis**: Compare activity records using the project's exploratory suppression metrics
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

RabbitMirror can be installed directly from GitHub.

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
rabbitmirror analyze detect-patterns your-history.html --output results.json
```

📖 **See [TUI Guide](TUI_GUIDE.md) for detailed TUI documentation**

#### Quick Installation
```bash
# Install latest version from GitHub
pip install git+https://github.com/DanteX86/RabbitMirror.git

# Or install a specific version
pip install git+https://github.com/DanteX86/RabbitMirror.git@v1.0.0
```

#### Download and Install
1. Go to [Releases](https://github.com/DanteX86/RabbitMirror/releases)
2. Download either:
   - `rabbitmirror-1.0.0-py3-none-any.whl` (recommended)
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

#### Detect Adversarial Patterns
```bash
rabbitmirror analyze detect-patterns your-watch-history.html --threshold 0.7 --output patterns.json
```

#### Analyze Content Suppression
```bash
rabbitmirror analyze analyze-suppression your-watch-history.html --period 30 --output suppression.json
```

#### Generate Profile Simulation
```bash
rabbitmirror analyze simulate your-watch-history.html --duration 30 --output simulated_profile.json
```

### Timestamp provenance

Parsing JSON/YAML outputs retain `entries`, `excluded_entries`, and `metadata`.
Missing or invalid event times are excluded from timestamp-dependent analysis,
while their original text and exclusion reasons remain available for review.
CSV/Excel parsing exports and direct analysis files have a neighboring
`.provenance.json` file containing the complete parsing evidence. Keep that
companion file with the analysis result. The TUI report and web analysis page
also provide provenance exports.

`timestamp` remains a local wall-time value for compatibility. Explicit numeric
offsets and UTC/GMT/Z also produce `timestamp_utc`; abbreviations such as PST/CST
remain unresolved. Date-only values are marked as date precision. These fields
do not establish that existing analysis engines handle timezone changes or
daylight-saving boundaries correctly.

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
- **`analyze`**: Analysis commands (cluster, detect-patterns, analyze-suppression, simulate)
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

#### Pattern Detection Parameters
- `--threshold`: Similarity threshold for pattern detection (default: 0.7)
- `--min-confidence`: Minimum confidence for pattern validity (default: 0.5)

#### Suppression Analysis Parameters
- `--period`: Baseline period in days (default: 30)
- `--threshold`: Suppression detection threshold (default: 0.5)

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
│   ├── adversarial_profiler.py  # Pattern detection engine
│   ├── suppression_index.py     # Suppression analysis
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

### 1. **Adversarial Pattern Detection**
Applies heuristics to recorded activity, including:
- Rapid viewing and repeated content
- Similar-title loops
- Unusual sessions and sequences
- Changes in topic patterns

These labels identify patterns to investigate; they do not establish an adversary, intent, or recommendation-system causation.

### 2. **Content Clustering**
Groups similar videos based on:
- Title similarity
- Temporal patterns
- Viewing frequency
- Content categories

### 3. **Suppression Analysis**
Compares two portions of the supplied history using:
- Recorded view counts
- Category distributions, when categories are present
- Relative changes between the compared portions

The current implementation uses a midpoint split of ordered records and does not implement temporal-pattern analysis. Its "suppression" labels describe exploratory comparisons, not confirmed content suppression.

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

### Pattern Detection
```json
{
  "patterns": [
    {
      "type": "suppression",
      "confidence": 0.85,
      "description": "Fewer political-content records in the compared watch-history segments",
      "timeframe": "2023-11-01 to 2023-11-30",
      "affected_categories": ["news", "politics"]
    }
  ]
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

# 3. Detect patterns
python run.py analyze detect-patterns watch-history.html --output patterns.json

# 4. Analyze suppression
python run.py analyze analyze-suppression watch-history.html --output suppression.json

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
python run.py analyze detect-patterns $HISTORY_FILE --output $OUTPUT_DIR/patterns.json
python run.py analyze analyze-suppression $HISTORY_FILE --output $OUTPUT_DIR/suppression.json

echo "Analysis complete! Results saved to $OUTPUT_DIR/"
```

---

**Maintained by Robert J. Ritter ([DanteX86](https://github.com/DanteX86)), with thanks to the project's contributors.**

*Empowering users with insights into their digital consumption patterns*
