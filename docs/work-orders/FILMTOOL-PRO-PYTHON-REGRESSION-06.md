# FILMTOOL-PRO-PYTHON-REGRESSION-06

**Scope:** Validate compatibility and regressions on Python 3.10, 3.11 and 3.12.

**Required checks:** Full pytest suite, prompt-builder and fixture tests, cue planner tests, material-plan validation, preset loading, compileall, package wheel build/install, desktop smoke, CLI smoke, optional materials and Whisper jobs.

**Status:** CI matrix exists and is used as the execution authority. Local test execution is NOT RUN. Exact-head run evidence must be recorded after the final branch commit; skipped desktop/CLI steps caused by earlier test failures do not count as passes.
