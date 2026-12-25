# Contributing to FerroStatik

Bug reports and improvement ideas are welcome.

1. `git clone https://github.com/ADLMedia/FerroStatik.git`
2. `pip install -r requirements-dev.txt` (Python 3.11+, tested on 3.13)
3. `python -m unittest discover -s tests -v`
4. `python -m ferrostatik`

## Rules
- Read [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) first: Tekla stays read-only, nothing is assumed silently.
- A new or changed code formula needs its clause number and a test against a published value.
- Do not commit real project models or screenshots of them. Use `tools/ornek_model.py`.
- Update `docs/CHANGELOG.md`.
