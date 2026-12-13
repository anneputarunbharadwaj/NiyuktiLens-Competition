# Phase 4B release verification

The competition demo ships on `release/competition-demo`. Release artifacts identify their exact Git commit in `MANIFEST.json`. Verify the workflow's displayed commit against that field and compare the accompanying SHA-256 before using an artifact.

## Publication scope

This branch has an independent root assembled from the allowlisted Phase 4A runtime, synthetic checks, screenshots and judge documentation. Private research history and official source files stay under separate custody. The package contains application code and a dependency lock. Dependencies are installed separately. Screenshots depict simulated data.

The audit script reads the raw parent headers and tree entries of each reachable release commit, checks approved paths and regular Git objects, and validates ZIP file content against Git. The workflow checks only the release ref and uploads the audited ZIP and checksum. The private repository's existing `main` remains subject to a separate repository-wide publication review.

## Verification sources

- [Exact commit runs and downloadable artifacts](https://github.com/anneputarunbharadwaj/NiyuktiLens/actions/workflows/release.yml?query=branch%3Arelease%2Fcompetition-demo)
- [Runnable demo and commands](../../README.md)
- [Architecture, Codex evidence and provenance](../submission/DEMO_RELEASE_EVIDENCE.md)

Use the test counts on the release's own run. The branch uses portable synthetic API tests and targeted fixture mutations. The attached archive can be checked with the loopback browser and API harness. The private Phase 4A suite covers additional project code and research controls.

## Competition and authority gates

The organizer's public page confirms an invitation-based workshop and a month-long competition. The entrant's organizer-issued instructions are needed for the deadline and timezone, required submission artifacts, repository visibility and final submission route. [GeeksforGeeks Build with Codex](https://www.geeksforgeeks.org/build-with-codex)

Keep official eligibility, RRB amendment activation, unapproved authoritative rules, human validation, Phase 3G and unseen generalization at **NO-GO**. The 52 frozen human review cases are preserved in controlled research. The demonstration uses fictional notices and synthetic profiles only.
