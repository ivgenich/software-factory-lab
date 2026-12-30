# This repository

- Proof tests go in `ext/tests/test_*.py`. Run one module from `ext/`:
  `python -B -m unittest discover -s tests -t tests -p test_NAME.py`.
- Then run `ruff check .`, `ruff format` on the files you changed, and `mypy`.
- The image's packages, ruff and mypy are installed; there is no Postgres and no Garmin login. A test that is
  skipped proves nothing: check that your proof test really runs. Name what could not run under `not_checked`.
- Add one line under `## [Unreleased]` in `CHANGELOG.md` when a user would notice the change.
- Do not edit `.github/`, `.claude/`, `scripts/`, `config/`, `vendor/`, `AGENTS.md`, `CLAUDE.md` or a lock file,
  nor what builds or deploys the image (`Dockerfile`, `entrypoint.sh`, `compose*.yaml`, `deploy/`) or sets up the checks
  (`pyproject.toml`, `ruff.toml`, `mypy.ini`).
  The one exception is a row in `scripts/ci-unittest-timings.json` for a new test module.
