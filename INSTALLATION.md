# RabbitMirror Installation Guide

## Research installation

Use Git and Python 3.11 or later. RabbitMirror 2.0.0 supersedes the July 2025 release. Some earlier development builds also reported `1.0.0`. Use a fresh virtual environment for each revision and keep the full commit SHA with your results.

In a new working directory on macOS or Linux, resolve `main` once and install that exact commit. To repeat a run, replace the `revision=` line with the full SHA you recorded, for example `revision=69dac71db465b95ed4ccffdb7a06fed3d27a60a4`.

```bash
repo=https://github.com/DanteX86/RabbitMirror.git
revision=$(git ls-remote --exit-code "$repo" refs/heads/main | cut -f1)
printf 'Research commit %s\n' "${revision:?Missing commit SHA}"
python3 -m venv .venv-research
source .venv-research/bin/activate
python -m pip install "rabbitmirror @ git+${repo}@${revision}"
python -m pip freeze | grep -i '^rabbitmirror @'
```

Check that the installed revision shown by `pip freeze` matches `$revision` before analyzing data. Record the Python version and dependencies as well. The SHA identifies the source code only.

## Historical release

Use the [July 14, 2025 release](https://github.com/DanteX86/RabbitMirror/releases/tag/v1.0.0) only to reproduce earlier work. The tag declared Python 3.9 or later. Its parser could substitute the current time for missing or invalid timestamps.

In a separate terminal, create a fresh environment for the commit tagged `v1.0.0`:

```bash
python3 -m venv .venv-historical
source .venv-historical/bin/activate
python -m pip install "rabbitmirror @ git+https://github.com/DanteX86/RabbitMirror.git@215c2be622abf3cf008709e44cb326eb2f7f3d5d"
```

If the original run used the release wheel (`rabbitmirror-1.0.0-py3-none-any.whl`) or source archive (`rabbitmirror-1.0.0.tar.gz`), install that downloaded file in its own fresh environment instead. Record the filename and SHA-256 digest.

## Development Installation

Use a separate environment for editable development installs. Local edits change the code that runs.

```bash
# Clone the repository
git clone https://github.com/DanteX86/RabbitMirror.git
cd RabbitMirror

# Install in development mode
pip install -e .

# Or install with development dependencies
pip install -e ".[dev]"
```

## Verify Installation

In the activated research environment, check the current CLI and parser help. The version string alone cannot identify the revision.

```bash
# Check version
rabbitmirror --version

# Run help
rabbitmirror --help

# Test basic functionality
rabbitmirror process parse --help
```

## Optional Dependencies

To include an extra, use one of these commands in place of the research install command, with the same `repo` and `revision` values:

```bash
# Web interface
python -m pip install "rabbitmirror[web] @ git+${repo}@${revision:?Missing commit SHA}"

# Development tools
python -m pip install "rabbitmirror[dev] @ git+${repo}@${revision:?Missing commit SHA}"

# All features
python -m pip install "rabbitmirror[all] @ git+${repo}@${revision:?Missing commit SHA}"
```

## Troubleshooting

### Installation Issues

Check that `python -m pip --version` points to the intended environment. If necessary, update pip there with `python -m pip install --upgrade pip`.

### Permission Issues

Create the virtual environment in a directory you can write to. On Windows, use `.venv-research\Scripts\activate.bat` in Command Prompt to activate it.

### Dependency Conflicts

Run `python -m pip check`. If dependencies conflict, repeat the [research installation](#research-installation) in a new directory with the SHA you recorded.

## Getting Started

After installation, see:
- [README.md](README.md) for basic usage
- [CONTRIBUTING.md](CONTRIBUTING.md) for development
- [docs/](docs/) for detailed documentation

## Support

- [GitHub Issues](https://github.com/DanteX86/RabbitMirror/issues)
- [Documentation](https://github.com/DanteX86/RabbitMirror/tree/main/docs)
- [Examples](https://github.com/DanteX86/RabbitMirror/tree/main/examples)
