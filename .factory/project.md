# This repository

- Proof tests go where `tests/test_*.py` fits. Run one from the top:
  `python -B -m unittest discover -s tests -t tests -p test_NAME.py`.
- Then run `ruff check --no-cache .`, `ruff format --check --no-cache .`.
- What the tests need is installed. There is no network for them. A skipped test proves nothing: check that
  your proof test really runs. Name what could not run under `not_checked`.
- Do not edit lockfiles, or what builds the project or sets up its tests and checks.
