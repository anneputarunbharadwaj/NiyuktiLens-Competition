from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Literal, assert_never

from . import __version__
from .evidence import ApplicationWindow, Bundle, EvidenceReference
from .models import (
    AgeRule,
    BirthWindowRule,
    Candidate,
    CertificationRule,
    ConditionalRule,
    DateRule,
    Decision,
    DomicileRule,
    ExperienceRule,
    GroupRule,
    ManualRule,
    MarksRule,
    Model,
    Outcome,
    Qualification,
    QualificationRule,
    Rule,
    SourcedRule,
    Verification,
)


class Check(Model):
    rule_id: str
    rule_version: int
    attribute: str
    requirement: str
    operator: str
    outcome: Outcome
    reason: str
    explanation: str
    verification: Verification | Literal["DERIVED"]
    evidence: tuple[EvidenceReference, ...] = ()
    evidence_complete: bool
    children: tuple[Check, ...] = ()


class ApplicationAvailability(Model):
    state: Literal["BEFORE_OPEN", "OPENING_TIME_UNSPECIFIED", "OPEN", "CLOSED", "UNKNOWN"]
    window: ApplicationWindow | None = None
    evidence: EvidenceReference | None = None


class Evaluation(Model):
    publication_id: str | None = None
    recruitment_id: str
    position_id: str
    snapshot_version: str
    evaluator_version: str
    evaluated_at: datetime
    decision: Decision
    verdict_scope: Literal["SYNTHETIC_CONTROL", "OFFICIAL_SCREENING"]
    decision_blockers: tuple[str, ...]
    screening_outcome: Outcome
    coverage_complete: bool
    coverage_gaps: tuple[str, ...]
    historical_notice: Literal[True] = True
    availability: ApplicationAvailability
    trace: Check


type Finding = tuple[Outcome, str, str]


def combine(operator: Literal["all", "any"], outcomes: tuple[Outcome, ...]) -> Outcome:
    if operator == "all":
        if Outcome.FAIL in outcomes:
            return Outcome.FAIL
        return Outcome.UNKNOWN if Outcome.UNKNOWN in outcomes else Outcome.PASS
    if Outcome.PASS in outcomes:
        return Outcome.PASS
    return Outcome.UNKNOWN if Outcome.UNKNOWN in outcomes else Outcome.FAIL


def compare(condition: bool) -> Finding:
    if condition:
        return Outcome.PASS, "SATISFIED", "The candidate input satisfies the stated requirement."
    return Outcome.FAIL, "NOT_SATISFIED", "The candidate input falls outside the requirement."


def missing(field: str) -> Finding:
    return Outcome.UNKNOWN, "CANDIDATE_DATA_MISSING", f"The candidate has not supplied {field}."


def birth_window(rule: BirthWindowRule, candidate: Candidate) -> Finding:
    group = candidate.category
    if candidate.dob is None or group is None:
        return missing("birth date or category")
    if candidate.other_age_relaxation is None:
        return missing("whether another age relaxation applies")
    if (
        candidate.other_age_relaxation
        or group.scheme != rule.scheme
        or group.applicability_confirmed is not True
    ):
        return Outcome.UNKNOWN, "APPLICABILITY_UNCERTAIN", "Age-band applicability needs review."
    if group.group not in rule.windows or group.vacancy not in (group.group, rule.open_group):
        return (
            Outcome.UNKNOWN,
            "APPLICABILITY_UNCERTAIN",
            "The selected category and vacancy do not establish a supported band.",
        )
    band = rule.windows[group.vacancy]
    if (
        rule.apprenticeship_relaxation_review
        and candidate.dob < band.first
        and (
            candidate.qualifications is None
            or any(
                item.kind == "ACT_APPRENTICESHIP" and item.status in (None, "COMPLETED")
                for item in candidate.qualifications
            )
        )
    ):
        return (
            Outcome.UNKNOWN,
            "APPLICABILITY_UNCERTAIN",
            "An apprenticeship could change the oldest allowed birth date under this notice.",
        )
    outcome, reason, _ = compare(band.first <= candidate.dob <= band.last)
    return (
        outcome,
        reason,
        f"The applicable birth interval is {band.first} through {band.last}, inclusive.",
    )


def completed_age(rule: AgeRule, birth: date | None) -> Finding:
    if birth is None:
        return missing("birth date")
    reference = rule.reference_date
    if birth > reference:
        return Outcome.FAIL, "NOT_SATISFIED", "The birth date is later than the reckoning date."
    anniversary = (birth.month, birth.day)
    if anniversary == (2, 29) and (reference.month, reference.day) == (2, 28):
        try:
            date(reference.year, 2, 29)
        except ValueError:
            earlier = reference.year - birth.year
            later = earlier - 1
            compare_earlier = (
                earlier >= rule.years if rule.operator == "at_least" else earlier <= rule.years
            )
            compare_later = (
                later >= rule.years if rule.operator == "at_least" else later <= rule.years
            )
            if rule.leap_day is None and compare_earlier != compare_later:
                return (
                    Outcome.UNKNOWN,
                    "RULE_AMBIGUOUS",
                    "The result depends on an unspecified leap-day convention.",
                )
            if rule.leap_day == "february_28":
                anniversary = (2, 28)
    age = reference.year - birth.year - ((reference.month, reference.day) < anniversary)
    return compare(age >= rule.years if rule.operator == "at_least" else age <= rule.years)


def credential_outcome(rule: QualificationRule, item: Qualification) -> Outcome:
    if item.kind != rule.kind and not item.equivalence_claimed:
        return Outcome.FAIL
    kind = Outcome.PASS if item.kind == rule.kind else Outcome.UNKNOWN
    combined = item.combined_disciplines or frozenset(
        (item.discipline or "").replace("_AND_", "_").split("_")
    )
    combination_needs_review = (
        rule.combined_streams_review and len(combined) > 1 and combined <= rule.disciplines
    )
    discipline = (
        Outcome.UNKNOWN
        if item.discipline is None
        or item.combined_disciplines
        or (
            item.discipline not in rule.disciplines
            and (item.equivalence_claimed or combination_needs_review)
        )
        else compare(item.discipline in rule.disciplines)[0]
    )
    completion = Outcome.UNKNOWN if item.status is None else compare(item.status == "COMPLETED")[0]
    cutoff = (
        Outcome.UNKNOWN
        if item.completed_on is None
        else compare(item.completed_on <= rule.deadline)[0]
    )
    recognized = Outcome.UNKNOWN if item.recognized is None else compare(item.recognized)[0]
    duration = Outcome.PASS
    if rule.minimum_years is not None:
        duration = (
            Outcome.UNKNOWN
            if item.duration_years is None
            else compare(item.duration_years >= rule.minimum_years)[0]
        )
    return combine("all", (kind, discipline, completion, cutoff, recognized, duration))


def qualification(rule: QualificationRule, profile: Candidate) -> Finding:
    if profile.qualifications is None:
        return missing("qualifications")
    result = combine(
        "any", tuple(credential_outcome(rule, item) for item in profile.qualifications)
    )
    if result is Outcome.UNKNOWN:
        return (
            result,
            "QUALIFICATION_UNCONFIRMED",
            "A credential has incomplete details or may require an equivalence review.",
        )
    return compare(result is Outcome.PASS)


def finding(rule: SourcedRule, candidate: Candidate) -> tuple[str, str, Finding]:
    if isinstance(rule, BirthWindowRule):
        return "dob and category", "inclusive_window", birth_window(rule, candidate)
    if isinstance(rule, AgeRule):
        return "dob", rule.operator, completed_age(rule, candidate.dob)
    if isinstance(rule, DateRule):
        actual = candidate.secondary_on
        return (
            rule.attribute,
            rule.operator,
            missing(rule.attribute)
            if actual is None
            else compare(
                actual <= rule.value if rule.operator == "on_or_before" else actual >= rule.value
            ),
        )
    if isinstance(rule, QualificationRule):
        return "qualifications", "matches_credential", qualification(rule, candidate)
    if isinstance(rule, MarksRule):
        score = candidate.score
        if score is None:
            return "score", "at_least", missing("marks and scale")
        if score.scale != rule.minimum.scale:
            return (
                "score",
                "at_least",
                (
                    Outcome.UNKNOWN,
                    "APPLICABILITY_UNCERTAIN",
                    "The rule gives no conversion between these score scales.",
                ),
            )
        return "score", "at_least", compare(score.value >= rule.minimum.value)
    if isinstance(rule, ExperienceRule):
        months = candidate.experience_months
        return (
            "experience_months",
            "at_least",
            missing("experience") if months is None else compare(months >= rule.minimum_months),
        )
    if isinstance(rule, DomicileRule):
        domicile = candidate.domicile
        return (
            "domicile",
            "one_of",
            missing("domicile") if domicile is None else compare(domicile in rule.allowed),
        )
    if isinstance(rule, CertificationRule):
        certifications = candidate.certifications
        return (
            "certifications",
            "contains",
            missing("certifications")
            if certifications is None
            else compare(rule.required in certifications),
        )
    if isinstance(rule, ManualRule):
        return rule.attribute, "manual", (Outcome.UNKNOWN, "RULE_AMBIGUOUS", rule.reason)
    raise TypeError(f"Unsupported sourced rule: {type(rule).__name__}")


def evaluated_leaf(
    rule: SourcedRule,
    candidate: Candidate,
    registry: dict[str, EvidenceReference],
) -> Check:
    attribute, operator, observed = finding(rule, candidate)
    refs = tuple(registry[key] for key in rule.evidence_ids if key in registry)
    evidence_complete = (
        bool(refs)
        and len(refs) == len(rule.evidence_ids)
        and all(item.verification is Verification.REVIEWED for item in refs)
    )
    if not evidence_complete:
        observed = (
            Outcome.UNKNOWN,
            "EVIDENCE_MISSING",
            "A required reviewed source citation is unavailable.",
        )
    elif rule.verification is Verification.PENDING:
        observed = Outcome.UNKNOWN, "REVIEW_PENDING", "This rule still needs manual review."
    elif rule.verification is Verification.AMBIGUOUS:
        observed = (
            Outcome.UNKNOWN,
            "RULE_AMBIGUOUS",
            "The official requirement has unresolved interpretation.",
        )
    outcome, reason, explanation = observed
    return Check(
        rule_id=rule.id,
        rule_version=rule.version,
        attribute=attribute,
        requirement=rule.requirement,
        operator=operator,
        outcome=outcome,
        reason=reason,
        explanation=explanation,
        verification=rule.verification,
        evidence=refs,
        evidence_complete=evidence_complete and rule.verification is Verification.REVIEWED,
    )


def evaluated_rule(
    rule: Rule,
    candidate: Candidate,
    registry: dict[str, EvidenceReference],
) -> Check:
    if isinstance(rule, SourcedRule):
        return evaluated_leaf(rule, candidate, registry)
    if isinstance(rule, GroupRule):
        checks = tuple(evaluated_rule(child, candidate, registry) for child in rule.children)
        outcome = combine(rule.type, tuple(child.outcome for child in checks))
        observed = (outcome, "COMBINED", f"The {rule.type.upper()} condition is {outcome}.")
    elif isinstance(rule, ConditionalRule):
        condition = evaluated_rule(rule.when, candidate, registry)
        if condition.outcome is Outcome.UNKNOWN:
            checks = (condition,)
            observed = (
                Outcome.UNKNOWN,
                "APPLICABILITY_UNCERTAIN",
                "The branch condition is unresolved.",
            )
        else:
            branch = rule.then if condition.outcome is Outcome.PASS else rule.otherwise
            if branch is None:
                checks = (condition,)
                observed = (
                    Outcome.PASS,
                    "INAPPLICABLE",
                    "Reviewed evidence establishes that the condition does not apply.",
                )
            else:
                selected = evaluated_rule(branch, candidate, registry)
                checks = (condition, selected)
                observed = (
                    selected.outcome,
                    "APPLICABLE_BRANCH",
                    "The established condition selects the evaluated branch.",
                )
    else:
        assert_never(rule)
    outcome, reason, explanation = observed
    return Check(
        rule_id=rule.id,
        rule_version=rule.version,
        attribute="derived",
        requirement=rule.requirement,
        operator=rule.type,
        outcome=outcome,
        reason=reason,
        explanation=explanation,
        verification="DERIVED",
        children=checks,
        evidence_complete=all(child.evidence_complete for child in checks),
    )


def application_availability(
    window: ApplicationWindow | None,
    registry: dict[str, EvidenceReference],
    clock: datetime,
) -> ApplicationAvailability:
    if window is None:
        return ApplicationAvailability(state="UNKNOWN")
    proof = registry.get(window.evidence_id)
    if proof is None or proof.verification is not Verification.REVIEWED:
        return ApplicationAvailability(state="UNKNOWN")
    local = clock.astimezone(window.closes_at.tzinfo)
    state: Literal["BEFORE_OPEN", "OPENING_TIME_UNSPECIFIED", "OPEN", "CLOSED"]
    if local.date() < window.opens_on:
        state = "BEFORE_OPEN"
    elif local >= window.closes_at + timedelta(minutes=1):
        state = "CLOSED"
    elif local.date() == window.opens_on:
        state = "OPENING_TIME_UNSPECIFIED"
    else:
        state = "OPEN"
    return ApplicationAvailability(state=state, window=window, evidence=proof)


def evaluate(bundle: Bundle, candidate: Candidate, *, clock: datetime | None = None) -> Evaluation:
    evaluated_at = clock or datetime.now(UTC)
    if evaluated_at.utcoffset() is None:
        raise ValueError("Evaluation time requires a time zone")
    registry = bundle.evidence()
    trace = evaluated_rule(bundle.rules.root, candidate, registry)
    decision = Decision.NEEDS_VERIFICATION
    blockers = []
    if not bundle.synthetic:
        blockers.append("OFFICIAL_VERDICT_APPROVAL_UNAVAILABLE")
    if not bundle.rules.coverage_complete:
        blockers.append("INCOMPLETE_REQUIREMENT_COVERAGE")
    if not trace.evidence_complete:
        blockers.append("INCOMPLETE_REVIEWED_EVIDENCE")
    if trace.outcome is Outcome.UNKNOWN:
        blockers.append("UNRESOLVED_SCREENING")
    if not blockers:
        if trace.outcome is Outcome.PASS:
            decision = Decision.ELIGIBLE
        elif trace.outcome is Outcome.FAIL:
            decision = Decision.NOT_ELIGIBLE
    return Evaluation(
        recruitment_id=bundle.rules.recruitment_id,
        position_id=bundle.rules.position_id,
        snapshot_version=bundle.rules.snapshot_version,
        evaluator_version=__version__,
        evaluated_at=evaluated_at,
        decision=decision,
        screening_outcome=trace.outcome,
        verdict_scope="SYNTHETIC_CONTROL" if bundle.synthetic else "OFFICIAL_SCREENING",
        decision_blockers=tuple(blockers),
        availability=application_availability(bundle.application_window, registry, evaluated_at),
        coverage_complete=bundle.rules.coverage_complete,
        coverage_gaps=bundle.rules.coverage_gaps,
        trace=trace,
    )
