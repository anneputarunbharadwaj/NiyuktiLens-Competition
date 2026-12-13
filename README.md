# NiyuktiLens

NiyuktiLens shows how a recruitment notice, its amendments and missing evidence affect a screening result. It compares the same simulated profile across notice editions, links findings to the exact clause and separates an application window from an eligibility decision.

This competition demo runs locally with three fictional notices. The overall result is always **Needs verification** and the approval desk is read-only.

![NiyuktiLens desktop overview](docs/verification/screenshots/workspace-desktop.png)

## Run the demo

Download the runnable ZIP and checksum from the [competition release](https://github.com/anneputarunbharadwaj/NiyuktiLens-Competition/releases/tag/v0.4.0), or clone this repository. Links and checks for a release are recorded against its exact commit.

Install **CPython 3.13.15**. Open a terminal at the root of the extracted ZIP or a checkout of this repository. The first dependency installation can use public PyPI. The running demo uses loopback only.

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --no-deps -r requirements.lock
& .\.venv\Scripts\python.exe -m pip check
& .\.venv\Scripts\python.exe -m uvicorn research.product_demo.api:create_app --factory --app-dir src --host 127.0.0.1 --port 8766 --no-access-log
```

If the Windows `py` launcher cannot find CPython 3.13.15, invoke that installation's `python.exe` with `-m venv .venv` in the first step.

### Ubuntu or macOS

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-deps -r requirements.lock
.venv/bin/python -m pip check
.venv/bin/python -m uvicorn research.product_demo.api:create_app --factory --app-dir src --host 127.0.0.1 --port 8766 --no-access-log
```

Open [the local workspace](http://127.0.0.1:8766).

## Judge walkthrough

1. Open **Notifications** and filter by recruitment type or simulated application window.
2. Open **Assistant Loco Pilot**. Run **Profile A** with **Compare both editions**. The fictional age comparison changes across the corrigendum. The overall status remains **Needs verification**.
3. Open the revised age citation to inspect its edition, document version, page and clause. Return to the existing assessment.
4. Run the incomplete profile and inspect the unresolved checks. Open **Research status** and **Approval desk** to see where independent evidence and approval are still needed.

[Two-minute demo script](docs/submission/JUDGE_DEMO.md) · [Assessment](docs/verification/screenshots/assessment-desktop.png) · [Citation viewer](docs/verification/screenshots/evidence-desktop.png) · [Mobile](docs/verification/screenshots/workspace-mobile.png)

## Verify

Use the Python executable from the virtual environment. Both the extracted ZIP and checkout support `python scripts/run_demo_checks.py --api-only`. The full check also needs Node 24 and an installed Chrome, Chromium or Edge. Set `NIYUKTILENS_BROWSER_PATH` for another installation path.

```sh
python scripts/run_demo_checks.py
```

The Git checkout additionally includes the demonstration tests, targeted mutation runner and package audit.

```sh
python -m pytest
python scripts/run_mutations.py
python scripts/build_demo_release.py "$(git rev-parse HEAD)" niyuktilens-demo.zip --smoke
python scripts/audit_release.py "$(git rev-parse HEAD)" --zip niyuktilens-demo.zip --checksum niyuktilens-demo.sha256
```

For the commit argument in PowerShell, use `(git rev-parse HEAD)`. The package manifest pins each file to the stated Git commit. The Windows and Ubuntu workflow builds and verifies the ZIP and SHA-256 for the checked-out revision. The release notes identify the exact hosted run and downloadable assets.

[Architecture and Codex evidence](docs/submission/DEMO_RELEASE_EVIDENCE.md) · [Judging evidence](docs/submission/JUDGING_EVIDENCE.md) · [Verification and limitations](docs/verification/PHASE_4C_FINAL_SUBMISSION_READINESS.md) · [Third-party notices](docs/submission/THIRD_PARTY_NOTICES.md) · [Windows and Ubuntu workflow](https://github.com/anneputarunbharadwaj/NiyuktiLens-Competition/actions/workflows/release.yml)

The original project code is released under the [MIT License](LICENSE).
