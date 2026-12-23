# Automated test validation

## Environment

The CI workflow uses Ubuntu 24.04, Python 3.10.18 and the direct dependency
versions declared in requirements-ci.txt.

OpenCV is installed as opencv-python-headless. This environment is for
automated tests, not interactive video preview. Do not install it alongside
another OpenCV package in the same environment.

Required dependencies and ArUco/PnP APIs are checked before running tests.

## Workflow triggers

The workflow runs on:
- Pushes to tugce/combined-validation.
- Pull request events where the workflow is present.
- Manual dispatch where supported by GitHub.

It is not yet configured to run on every branch push.

## Verified result

Commit: fd4adf1d659183382654e0a73e469f9d87ac7417

GitHub Actions run:
https://github.com/FatmaAydogan/autonomous-drone-system/actions/runs/51452510384

Observed Ubuntu result:

```text
2511 passed, 127 subtests passed in 3.82s
```

The same test counts passed in a separate clean macOS virtual environment.
No skipped tests were reported in these runs.

## Running tests

Use a separate Python 3.10 environment:

```bash
python -m pip install -r requirements-ci.txt
python -m pip check
python -m pytest -q --tb=short -rs tests
```

The dependency file pins direct dependencies; it is not a complete lock
of transitive dependencies.

## Scope

Automated tests do not require a physical camera or running SITL.
They do not establish physical flight safety, real-camera calibration
accuracy or operational mission execution.

The separate passive SITL position check is documented in
sitl-position-validation.md.