# Acceptance tests

Run:
`python -m pytest tests/acceptance/ -v`
`python -m pytest tests/acceptance/ --junitxml=acceptance-results.xml`

FFmpeg and FFprobe are required for media/render tests. A skip is a BLOCKED capability, never a PASS. See docs/evidence/FILMTOOL-ACCEPTANCE-REPORT.md.
