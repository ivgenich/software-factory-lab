# This repository

- A small command line tool, standard library only. Proof tests go in `tests/test_*.py`. Run one module from the top folder:
  `python -B -m pytest tests/test_NAME.py`.
- Then run `ruff check .`, `ruff format --check .` and `mypy`. pytest, ruff and mypy are installed.
- There is no changelog. Change the README when a user would notice the change.
- Do not edit `.github/`, `AGENTS.md`, `pyproject.toml` or `requirements-dev.txt`.
