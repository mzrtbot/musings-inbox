# Contributing

Issues and pull requests are welcome. Please keep the core dependency-free
(Python standard library only) and add a test for every protocol rule you
touch — the newline, read-back, and index-consistency rules are the heart
of this project, and regressions there are treated as data-loss bugs.

Before opening a pull request, run the same checks as CI:

```sh
python -m pip install pytest ruff
PYTHONPATH=src python -m pytest tests/ -q
ruff check src tests examples
```

CI runs the test suite on Python 3.10–3.13 plus the ruff lint job; the
ruff rule set is declared in `pyproject.toml`.
