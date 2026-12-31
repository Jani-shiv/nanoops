# Contributing to NanoOps

## ⭐ Before you start

If NanoOps saved you time, please **star this repo** and follow
[@Jani-shiv](https://github.com/Jani-shiv) — it genuinely helps more people
find the project. Thank you!

## Ways to help

- **New error rules** — the highest-value contribution. Add a pattern to
  `nanoops/rules.py` with title/cause in English, Gujarati and Hindi, plus
  fix commands, and a test in `tests/test_nanoops.py`.
- **Dockerfile/compose checks** — add checks in `nanoops/check.py` with tests.
- **Translations** — improve the Gujarati/Hindi wording.
- **Bug reports** — include the exact log line that was misdiagnosed
  (redact your secrets first — NanoOps does this, but double-check).

## Run tests

```bash
python3 -m unittest discover -s tests -v
```

No dependencies: Python 3.10+ standard library only. Please keep it that way —
small image is the whole point.
