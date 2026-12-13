# Phase 4C final submission readiness

This standalone candidate preserves the approved sanitized root `c4685d515de93f0b16459f83f7f49c90ad8873f8`. Its current Git revision and the ZIP manifest identify the exact proposed release. [Planned GitHub repository](https://github.com/anneputarunbharadwaj/NiyuktiLens-Competition)

## Verification methodology

Verify the raw Git parent chain and the allowlisted file inventory for both revisions. Check text for credential and contact markers, inspect all included screenshots, and check PNG structure and metadata. Inspect ZIP members and compare their hashes and bytes to the reviewed Git objects. A release candidate can be rehearsed locally using the commands in the README. Only completed jobs at the standalone head count as its hosted results.

The earlier sanitized Phase 4B release passed Windows and Ubuntu checks. Those runs establish the behavior of the shared application, fixtures and tests at their recorded revision. The standalone packaging uses a different commit, which the new manifest records along with its distinct file set and checksum.

## Release and competition gates

| Gate | Prepared status |
| --- | --- |
| Local demonstration | Synthetic package prepared for independent rehearsal. |
| Public publication | Owner authorization and confirmation of code publication rights and judge-use terms are pending. |
| Hosted Windows and Ubuntu CI | Workflow prepared for the future public destination and exact SHA. |
| Competition submission | Official entrant instructions and separate submission authorization are pending. |
| Production eligibility | **NO-GO**. The demonstration always ends in **Needs verification**. |
| RRB amendment activation, genuine human validation and Phase 3G | **NO-GO**. All 52 frozen human cases remain under separate custody. |

[Reproducible setup and checks](../../README.md) · [Judge evidence and gaps](../submission/JUDGING_EVIDENCE.md) · [Dependency notices](../submission/THIRD_PARTY_NOTICES.md) · [Prepared CI workflow](https://github.com/anneputarunbharadwaj/NiyuktiLens-Competition/actions/workflows/release.yml)
