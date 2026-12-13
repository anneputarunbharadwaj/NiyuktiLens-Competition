from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    field_serializer,
    model_validator,
)


def parse_civil_date(value: object) -> date:
    if type(value) is date:
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value)
    raise ValueError("Use a civil date in YYYY-MM-DD form")


CivilDate = Annotated[date, BeforeValidator(parse_civil_date)]
Identifier = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")]
Code = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9_]{0,59}$")]
ShortText = Annotated[str, Field(min_length=1, max_length=360, pattern=r"\S")]
Version = Annotated[int, Field(strict=True, ge=1)]
Years = Annotated[int, Field(strict=True, ge=0, le=120)]
Months = Annotated[int, Field(strict=True, ge=0, le=960)]
Page = Annotated[int, Field(strict=True, ge=1, le=9999)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Outcome(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class Decision(StrEnum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    NEEDS_VERIFICATION = "NEEDS_VERIFICATION"


class Verification(StrEnum):
    REVIEWED = "REVIEWED"
    PENDING = "PENDING"
    AMBIGUOUS = "AMBIGUOUS"


class Category(Model):
    scheme: Code
    group: Code
    vacancy: Code
    applicability_confirmed: StrictBool | None = None


class Qualification(Model):
    kind: Literal["DEGREE", "DIPLOMA", "ITI", "ACT_APPRENTICESHIP"]
    discipline: Code | None = None
    status: Literal["COMPLETED", "PURSUING", "AWAITING_RESULT"] | None = None
    completed_on: CivilDate | None = None
    recognized: StrictBool | None = None
    duration_years: Years | None = None
    equivalence_claimed: StrictBool = False
    combined_disciplines: Annotated[frozenset[Code], Field(min_length=2, max_length=6)] | None = (
        None
    )

    @model_validator(mode="after")
    def validate_completion(self) -> Self:
        if self.completed_on is not None and self.status != "COMPLETED":
            raise ValueError("A completion date requires COMPLETED status")
        return self


class Score(Model):
    value: Annotated[Decimal, Field(ge=0, le=100, max_digits=6, decimal_places=3)]
    scale: Literal["PERCENT", "CGPA_10", "CGPA_4"]

    @model_validator(mode="after")
    def validate_scale(self) -> Self:
        if self.value > scale_maximum(self.scale):
            raise ValueError("Score exceeds its stated scale")
        return self


def scale_maximum(scale: str) -> int:
    return {"PERCENT": 100, "CGPA_10": 10, "CGPA_4": 4}[scale]


class Candidate(Model):
    dob: CivilDate | None = None
    category: Category | None = None
    other_age_relaxation: StrictBool | None = None
    secondary_on: CivilDate | None = None
    qualifications: Annotated[tuple[Qualification, ...], Field(max_length=20)] | None = None
    score: Score | None = None
    experience_months: Months | None = None
    domicile: Code | None = None
    certifications: Annotated[tuple[Code, ...], Field(max_length=20)] | None = None

    @model_validator(mode="after")
    def validate_chronology(self) -> Self:
        if self.dob is not None:
            dates = (self.secondary_on, *(item.completed_on for item in self.qualifications or ()))
            if any(value is not None and value < self.dob for value in dates):
                raise ValueError("A qualification cannot predate birth")
        return self


class RuleBase(Model):
    id: Identifier
    version: Version = 1
    requirement: ShortText


class SourcedRule(RuleBase):
    evidence_ids: Annotated[tuple[Identifier, ...], Field(max_length=8)] = ()
    verification: Verification = Verification.PENDING


class Bounds(Model):
    first: CivilDate
    last: CivilDate

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.first > self.last:
            raise ValueError("First birth date must be on or before the last birth date")
        return self


class BirthWindowRule(SourcedRule):
    type: Literal["dob_window"]
    reference_date: CivilDate
    scheme: Code
    open_group: Code
    windows: Annotated[dict[Code, Bounds], Field(min_length=1, max_length=20)]
    apprenticeship_relaxation_review: StrictBool = False

    @model_validator(mode="after")
    def validate_windows(self) -> Self:
        baseline = self.windows.get(self.open_group)
        if baseline is None:
            raise ValueError("Open category must have a published birth window")
        if any(
            window.last != baseline.last or window.first > baseline.first
            for window in self.windows.values()
        ):
            raise ValueError("Relaxed bands must preserve the youngest date and extend the oldest")
        if baseline.last > self.reference_date:
            raise ValueError("Birth window extends beyond the reference date")
        return self


class AgeRule(SourcedRule):
    type: Literal["age"]
    operator: Literal["at_least", "at_most"]
    years: Years
    reference_date: CivilDate
    leap_day: Literal["february_28", "march_1"] | None = None


class DateRule(SourcedRule):
    type: Literal["date"]
    attribute: Literal["secondary_on"]
    operator: Literal["on_or_before", "on_or_after"]
    value: CivilDate


class QualificationRule(SourcedRule):
    type: Literal["qualification"]
    kind: Literal["DEGREE", "DIPLOMA", "ITI", "ACT_APPRENTICESHIP"]
    disciplines: Annotated[frozenset[Code], Field(min_length=1, max_length=80)]
    deadline: CivilDate
    minimum_years: Years | None = None
    combined_streams_review: StrictBool = False

    @field_serializer("disciplines")
    def serialize_disciplines(self, value: frozenset[str]) -> list[str]:
        return sorted(value)

    @model_validator(mode="after")
    def validate_duration(self) -> Self:
        if self.minimum_years is not None and self.minimum_years == 0:
            raise ValueError("A qualification duration must be positive")
        return self


class MarksRule(SourcedRule):
    type: Literal["marks"]
    minimum: Score


class ExperienceRule(SourcedRule):
    type: Literal["experience"]
    minimum_months: Months


class DomicileRule(SourcedRule):
    type: Literal["domicile"]
    allowed: Annotated[frozenset[Code], Field(min_length=1, max_length=40)]

    @field_serializer("allowed")
    def serialize_allowed(self, value: frozenset[str]) -> list[str]:
        return sorted(value)


class CertificationRule(SourcedRule):
    type: Literal["certification"]
    required: Code


class ManualRule(SourcedRule):
    type: Literal["manual"]
    attribute: ShortText
    reason: ShortText


class GroupRule(RuleBase):
    type: Literal["all", "any"]
    children: Annotated[tuple[Rule, ...], Field(min_length=2, max_length=32)]


class ConditionalRule(RuleBase):
    type: Literal["conditional"]
    when: Rule
    then: Rule
    otherwise: Rule | None = None


type Rule = Annotated[
    BirthWindowRule
    | AgeRule
    | DateRule
    | QualificationRule
    | MarksRule
    | ExperienceRule
    | DomicileRule
    | CertificationRule
    | ManualRule
    | GroupRule
    | ConditionalRule,
    Field(discriminator="type"),
]


def children_of(rule: Rule) -> tuple[Rule, ...]:
    if isinstance(rule, GroupRule):
        return rule.children
    if isinstance(rule, ConditionalRule):
        return (
            (rule.when, rule.then)
            if rule.otherwise is None
            else (rule.when, rule.then, rule.otherwise)
        )
    return ()


def conjuncts(rule: Rule) -> tuple[Rule, ...]:
    if isinstance(rule, GroupRule) and rule.type == "all":
        return tuple(leaf for child in rule.children for leaf in conjuncts(child))
    return (rule,)


def validate_conjunction(rule: GroupRule) -> None:
    minimum_age: dict[tuple[date, str | None], int] = {}
    maximum_age: dict[tuple[date, str | None], int] = {}
    earliest, latest = date.min, date.max
    domiciles: frozenset[str] | None = None
    for child in conjuncts(rule):
        if isinstance(child, AgeRule):
            key = (child.reference_date, child.leap_day)
            if child.operator == "at_least":
                minimum_age[key] = max(minimum_age.get(key, 0), child.years)
            else:
                maximum_age[key] = min(maximum_age.get(key, 120), child.years)
        elif isinstance(child, DateRule):
            if child.operator == "on_or_before":
                latest = min(latest, child.value)
            else:
                earliest = max(earliest, child.value)
        elif isinstance(child, DomicileRule):
            domiciles = child.allowed if domiciles is None else domiciles & child.allowed
    if (
        earliest > latest
        or domiciles == frozenset()
        or any(value > maximum_age.get(key, 120) for key, value in minimum_age.items())
    ):
        raise ValueError(f"Contradictory mandatory bounds in {rule.id}")


class RuleSet(Model):
    schema_version: Literal[1]
    recruitment_id: Identifier
    position_id: Identifier
    snapshot_version: Identifier
    coverage_complete: StrictBool
    coverage_gaps: tuple[ShortText, ...] = ()
    root: Rule

    @model_validator(mode="after")
    def validate_rules(self) -> Self:
        if self.coverage_complete == bool(self.coverage_gaps):
            raise ValueError("Incomplete coverage must list gaps; complete coverage cannot")
        seen: set[str] = set()
        pending = [(self.root, 1)]
        while pending:
            rule, depth = pending.pop()
            if rule.id in seen or depth > 12 or len(seen) >= 128:
                raise ValueError("Rules must have unique IDs and stay within tree size limits")
            seen.add(rule.id)
            if isinstance(rule, GroupRule) and rule.type == "all":
                validate_conjunction(rule)
            pending.extend((child, depth + 1) for child in children_of(rule))
        return self
