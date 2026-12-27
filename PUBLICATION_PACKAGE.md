# 🚀 RabbitMirror - Publication Package

Robert J. Ritter maintains RabbitMirror as an independent research project at Augustus InfoSec Research Laboratory. It describes recorded YouTube viewing activity. Watch history alone cannot establish suppression, manipulation, or why a video was recommended.

**Current source.** [`pyproject.toml`](pyproject.toml) requires Python 3.11 or later. For research, follow the [source installation instructions](README.md#installation) and record the commit SHA. The [July 14, 2025 GitHub release](https://github.com/DanteX86/RabbitMirror/releases/tag/v1.0.0) (`v1.0.0`) [declared Python 3.9 or later](https://github.com/DanteX86/RabbitMirror/blob/v1.0.0/pyproject.toml).

**Release verification.** Check [GitHub Releases](https://github.com/DanteX86/RabbitMirror/releases) and [PyPI](https://pypi.org/project/rabbitmirror/) for the version and files available from each service. Report test, coverage, security and build results against the exact revision reviewed.

<details>
<summary>Archived 2025 packaging plan and checklist</summary>

The checkmarks record historical claims. The `v1.0.0` tag already exists. Do not run these commands for a new release.

## 📦 Package Contents

### ✅ **Distribution Files**
- `dist/rabbitmirror-1.0.0-py3-none-any.whl` - Universal wheel package
- `dist/rabbitmirror-1.0.0.tar.gz` - Source distribution

### ✅ **Configuration Files**
- `pyproject.toml` - Modern Python packaging configuration
- `setup.py` - Legacy setup script for compatibility
- `requirements.txt` - Production dependencies
- `requirements-dev.txt` - Development dependencies
- `MANIFEST.in` - Package manifest

### ✅ **Documentation**
- `README.md` - Comprehensive user guide
- `CHANGELOG.md` - Version history and release notes
- `CONTRIBUTING.md` - Contributor guidelines
- `LICENSE` - MIT License
- `PUBLICATION_READINESS_REPORT.md` - Quality assurance report

### ✅ **CI/CD & Automation**
- `.github/workflows/publish.yml` - GitHub Actions for PyPI publishing
- `scripts/release.sh` - Automated release script
- `.pre-commit-config.yaml` - Code quality hooks

### **Historical QA claims (unverified)**
- The 2025 notes report 523 of 524 tests passing.
- 80% code coverage
- Security scan passed (0 vulnerabilities)
- Type checking passed (mypy)
- Package validation passed (twine check)

## 🔧 Historical publication instructions

### **Option 1: Automated Release**
```bash
# Make release script executable
chmod +x scripts/release.sh

# Test release to Test PyPI
./scripts/release.sh 1.0.0 --test-pypi

# Production release to PyPI
./scripts/release.sh 1.0.0
```

### **Option 2: Manual Publication**

#### **Step 1: Test on Test PyPI**
```bash
# Upload to Test PyPI
python -m twine upload --repository testpypi dist/*

# Test installation
pip install -i https://test.pypi.org/simple/ rabbitmirror==1.0.0
```

#### **Step 2: Production PyPI Release**
```bash
# Upload to production PyPI
python -m twine upload dist/*

# Verify installation
pip install rabbitmirror==1.0.0
```

#### **Step 3: GitHub Release**
```bash
# Create git tag
git tag -a v1.0.0 -m "Release version 1.0.0"
git push origin v1.0.0

# Create GitHub release (using GitHub CLI)
gh release create v1.0.0 dist/*.tar.gz dist/*.whl \
  --title "Release 1.0.0" \
  --notes "See CHANGELOG.md for detailed changes."
```

## 🎯 Pre-Publication Checklist

### **Essential Requirements**
- [ ] All tests pass (523/524 reported)
- [x] No security vulnerabilities (bandit scan clean)
- [x] Package builds successfully
- [x] CLI works correctly (`rabbitmirror --help`)
- [x] Documentation complete
- [x] License included (MIT)
- [x] Dependencies properly declared
- [x] Version tagged (1.0.0)

### **Quality Checks**
- [x] Code follows Python standards
- [x] Type hints complete (mypy passed)
- [x] Error handling comprehensive
- [x] Docstrings complete
- [x] Examples provided
- [x] Distribution packages validated

### **Package metadata checklist**
- [x] PyPI metadata complete
- [x] Package description formatted
- [x] Keywords and classifiers set
- [x] URLs and contact info provided
- [x] Entry points configured
- [x] Package data included

</details>

## 📋 Current package metadata

```toml
[project]
name = "rabbitmirror"
version = "2.0.0"
description = "YouTube watch-history analysis for digital investigations"
authors = [{name = "Robert J. Ritter"}]
license = {text = "MIT"}
requires-python = ">=3.11"
```

### **Key Features**
- **Local analysis** of user-provided watch-history exports
- **Descriptive analysis** of activity counts, title clusters and changes in recorded viewing
- **Multiple Formats**: JSON, CSV, YAML, Excel export
- **CLI Interface**: Full command-line interface
- **Web Interface**: Optional Flask-based web UI
- **Extensible**: Modular design for customization

### **Target Audience**
- Data scientists and researchers
- Privacy advocates
- Content creators
- Academic researchers
- Developers building on YouTube data

## 🔗 Distribution Links

### **GitHub Repository**
- Main: https://github.com/DanteX86/RabbitMirror
- Releases: https://github.com/DanteX86/RabbitMirror/releases
- Issues: https://github.com/DanteX86/RabbitMirror/issues

### **Documentation**
- User Guide: README.md
- Documentation source: https://github.com/DanteX86/RabbitMirror/tree/main/docs
- Contributing: CONTRIBUTING.md
- Changelog: CHANGELOG.md

<details>
<summary>Archived 2025 outreach plan and proposed metrics</summary>

## 📈 Post-Publication Tasks

### **Immediate (Day 1)**
1. Verify PyPI package page
2. Test installation from PyPI
3. Update project URLs
4. Announce on social media
5. Submit to Python Weekly

### **Short-term (Week 1)**
1. Monitor for user issues
2. Update documentation based on feedback
3. Respond to initial user questions
4. Write blog post about the tool
5. Submit to relevant communities

### **Long-term (Month 1)**
1. Gather user feedback
2. Plan next features
3. Improve documentation
4. Build community
5. Consider conference presentations

## 🎉 Success Metrics

### **Technical Metrics**
- PyPI download statistics
- GitHub stars and forks
- Issue resolution time
- Community contributions
- Documentation views

### **Impact Metrics**
- User feedback quality
- Research citations
- Media coverage
- Community adoption
- Academic partnerships

</details>

## 📞 Support & Contact

### **Getting Help**
- GitHub Issues: For bug reports and feature requests
- Maintainer: [Robert J. Ritter](https://github.com/DanteX86)

### **Contributing**
- See CONTRIBUTING.md for detailed guidelines
- Code of conduct: Be respectful and constructive
- Pull requests welcome for improvements

## 📄 Legal & Licensing

### **License**
- MIT License - see LICENSE file
- Free for commercial and non-commercial use
- Attribution required

### **Privacy**
Keep personal exports and provenance files private. Review reports before sharing and consider who can access any web deployment or external integration. See the [README](README.md) for evidence limits and privacy guidance.
