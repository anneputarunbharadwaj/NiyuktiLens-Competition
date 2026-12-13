# Phase 4C final submission readiness

This standalone repository preserves the approved sanitized root `c4685d515de93f0b16459f83f7f49c90ad8873f8` and the audited Phase 4C preparation commit `eaead2caef2c932224a3520606cead4a6964a98a`. The competition release records the exact licensed commit, SHA-256 and hosted jobs. [Competition release](https://github.com/anneputarunbharadwaj/NiyuktiLens-Competition/releases/tag/v0.4.0)

## Verification methodology

Verify the raw Git parent chain and the allowlisted file inventory for each revision. Check text for credential and contact markers, inspect all included screenshots, and check PNG structure and metadata. Inspect ZIP members and compare their hashes and bytes to the reviewed Git objects. Rehearse the release locally using the README. Match completed hosted jobs to the SHA in the release manifest.

The earlier sanitized Phase 4B release passed Windows and Ubuntu checks. Those runs establish the behavior of the shared application, fixtures and tests at their recorded revision. The standalone packaging uses a different commit, which the new manifest records along with its distinct file set and checksum.

## Release and competition gates

| Gate | Prepared status |
| --- | --- |
| Local demonstration | Synthetic package and reproducible rehearsal commands. |
| Public publication | The owner authorized the standalone repository and confirmed rights to publish. The original code uses MIT. |
| Hosted Windows and Ubuntu CI | The release notes link the exact run and its two jobs. |
| Competition submission | Official entrant instructions and separate submission authorization are pending. |
| Production eligibility | **NO-GO**. The demonstration always ends in **Needs verification**. |
| RRB amendment activation, genuine human validation and Phase 3G | **NO-GO**. All 52 frozen human cases remain under separate custody. |

[Reproducible setup and checks](../../README.md) · [Judge evidence and gaps](../submission/JUDGING_EVIDENCE.md) · [Dependency notices](../submission/THIRD_PARTY_NOTICES.md) · [Prepared CI workflow](https://github.com/anneputarunbharadwaj/NiyuktiLens-Competition/actions/workflows/release.yml)
