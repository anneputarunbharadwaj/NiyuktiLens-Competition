# Architecture and Codex evidence

Indian public recruitment notices may use several editions, deadlines and supporting documents. NiyuktiLens makes those dependencies visible. A judge can reproduce a fictional age-band change and inspect which source and facts led to it.

## Architecture and data flow

```mermaid
flowchart LR
    Browser[Browser with a simulated profile] --> API[Loopback FastAPI service]
    API --> Validate[Strict scope and input validation]
    Validate --> Fixtures[Four pinned fictional editions]
    Fixtures --> Evaluate[Stateless Python evaluator]
    Evaluate --> Result[Rule comparisons and scoped citations]
    Result --> Review[Overall needs verification]
    API --> Desk[Read-only approval desk]
```

The browser keeps selections for the current page session. The service takes only structured demonstration inputs and serves fixed local assets. Each cited clause carries a notice ID, source edition, document version, page and locator. Shared citations across versions must identify identical source evidence. A future or ambiguous edition is withheld. A runtime with the pinned dependencies has no database or source vault and makes no network requests for the demonstration.

## Development evidence

| Stage | Work performed with Codex |
| --- | --- |
| Understand and plan | Defined the candidate and reviewer workflow, separated recruitment screening from authority, designed fixture provenance and abstention gates. |
| Implement and debug | Built the typed evaluator and local browser workspace. Hardened response validation, replay chronology, citation binding, error recovery and archive generation. |
| Test | Executed Python, browser, fixture-boundary, packaging and targeted mutation checks. The [release workflow](https://github.com/anneputarunbharadwaj/NiyuktiLens-Competition/actions/workflows/release.yml) identifies the exact revision for each hosted run. |
| Independent review | A separate Codex reviewer inspected code and synthetic evidence, reproduced issues in citation and assessment handling, and rechecked the corrections. A separate Phase 4B publication review checked the original sanitized root and package. |
| Package and automate | Preserved the approved release root in a standalone history and added competition documentation and the separate destination's Windows and Ubuntu workflow. |

The Codex desktop session used the configured GPT-6.2-Sol with xhigh effort for multi-part verification and adversarial review. Deterministic tools performed the repeatable build and checks. No prompts, transcripts or personal candidate records ship with the demo.

## Scope of the evidence

The parentless Phase 4B release commit `c4685d515de93f0b16459f83f7f49c90ad8873f8` supplies the reviewed runtime and synthetic tests. Earlier research evidence remains under separate custody. Phase 4C adds judge documentation and standalone release wiring. Git history records those changes at their actual commit dates.

Automated tests and independent Codex reviews establish engineering behavior. Genuine human reviewers must authorize any official rule and adjudicate holdout answers. Production eligibility, official amendment activation, human validation, Phase 3G and unseen generalization remain **NO-GO**. [Judging evidence and gaps](JUDGING_EVIDENCE.md)
