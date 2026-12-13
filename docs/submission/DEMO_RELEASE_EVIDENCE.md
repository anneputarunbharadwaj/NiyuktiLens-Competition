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
| Test | Executed automated Python, browser, fixture-boundary, packaging and targeted mutation checks. The [release workflow](https://github.com/anneputarunbharadwaj/NiyuktiLens/actions/workflows/release.yml?query=branch%3Arelease%2Fcompetition-demo) provides exact-head hosted evidence when jobs complete. |
| Independent review | A separate Codex reviewer inspected code and synthetic evidence, reproduced defects, and rechecked fixes. Phase 4B uses an additional independent publication review. |
| Package and automate | Exported only the audited demo files into clean Git history and a reproducible ZIP, with configured Windows and Ubuntu checks. |

The Codex desktop session used the configured GPT-6.2-Sol with xhigh effort for multi-part verification and adversarial review. Deterministic tools performed the repeatable build and checks. No prompts, transcripts or personal candidate records ship with the demo.

## Scope of the evidence

The private Phase 4A evidence baseline is `8a5af6b48a5618a0bff14ddacaff589f0a40ac13`. The shared runtime came from reviewed implementation `8aa9063c9677530e5ef41f53254d98cb050ba69a`. Their reported private suite results apply to that research inventory. This clean-history release carries only the synthetic runtime and tests that run with it.

Automated tests and independent Codex reviews establish engineering behavior. Genuine human reviewers must authorize any official rule and adjudicate holdout answers. Production eligibility, official amendment activation, human validation, Phase 3G and unseen generalization remain **NO-GO**.
