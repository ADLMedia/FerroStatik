# FerroStatik Release Process

No installer is published during development. Pushing a tag does not start a release.

## 1. Bump the version
- `ferrostatik/__init__.py` (`__version__`)
- `pyproject.toml` (`version`)
- `docs/CHANGELOG.md` (`## [X.Y.Z] - YYYY-MM-DD`)

If the bridge source changed, rebuild it with `sh bridge/derle.sh` on a PC with Tekla and commit `bridge/bin/`. The release runner has no Tekla and uses the committed files. If the file format changed, run `python tools/ornek_model.py`.

## 2. Tag
```powershell
git tag -a vX.Y.Z -m "FerroStatik vX.Y.Z"
git push origin main --follow-tags
```
Then run [`release.yml`](../.github/workflows/release.yml) by hand from **Actions → Run workflow** with the tag selected. It validates the version, runs the tests, builds the setup, installs it silently, analyses the sample project with the installed program and publishes `FerroStatik_Setup_vX.Y.Z.exe` with `SHA256SUMS.txt`.

## 3. Local build
Run in Git Bash:
```bash
sh kurulum/paketle.sh
```
