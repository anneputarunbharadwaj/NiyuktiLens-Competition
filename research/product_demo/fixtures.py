"""Fictional notice data backed by inspectable, versioned fixture clauses."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from niyuktilens.engine import application_availability
from niyuktilens.evidence import ApplicationWindow, Bundle, Citation, Document
from niyuktilens.models import (
    BirthWindowRule,
    Bounds,
    GroupRule,
    ManualRule,
    QualificationRule,
    RuleSet,
    Verification,
)

IST = timezone(timedelta(hours=5, minutes=30))
REPLAY = datetime(2026, 6, 18, 14, tzinfo=IST)
AGE_CUTOFF = date(2026, 7, 1)
type Credential = Literal["DEGREE", "DIPLOMA", "ITI"]


@dataclass(frozen=True)
class Notice:
    id: str
    title: str
    issuer: str
    code: str
    track: str
    summary: str
    kind: Credential
    discipline: str
    credential: str
    maximum_age: int
    opened: date
    closes: date
    issued: date
    revised: date | None = None


NOTICES = (
    Notice(
        "rail-operations",
        "Assistant Loco Pilot",
        "Rail Operations Board",
        "ROB-DEMO-01",
        "Rail operations",
        "A technical role with an age-band revision and a separate medical review.",
        "DEGREE",
        "MECHANICAL",
        "Mechanical engineering degree",
        30,
        date(2026, 6, 1),
        date(2026, 6, 30),
        date(2026, 5, 21),
        date(2026, 6, 15),
    ),
    Notice(
        "infrastructure",
        "Junior Technical Assistant",
        "Public Infrastructure Agency",
        "PIA-DEMO-02",
        "Engineering",
        "A civil engineering diploma and award-date check for a closed window.",
        "DIPLOMA",
        "CIVIL",
        "Civil engineering diploma",
        32,
        date(2026, 5, 28),
        date(2026, 6, 10),
        date(2026, 5, 19),
    ),
    Notice(
        "public-records",
        "Records Assistant",
        "Public Services Commission",
        "PSC-DEMO-03",
        "Administration",
        "A records role with qualification review and an upcoming application window.",
        "DEGREE",
        "RECORDS",
        "Records management degree",
        33,
        date(2026, 6, 24),
        date(2026, 7, 10),
        date(2026, 6, 8),
    ),
)


def build(notice: Notice, *, edition: Literal["original", "revision"]) -> Bundle:
    docs = [
        Document(
            id=f"{notice.id}-notice",
            version=1,
            recruitment_id=notice.id,
            position_id=notice.id,
            title=f"{notice.code} · Demonstration notice",
            authority=notice.issuer,
            provenance="SYNTHETIC",
            publication_date=notice.issued,
            reviewed_on=notice.issued,
            page_count=2,
        )
    ]
    age_source = docs[0]
    maximum = notice.maximum_age
    if edition == "revision":
        if notice.revised is None:
            raise ValueError("No fictional revision is registered")
        maximum += 3
        age_source = Document(
            id=f"{notice.id}-corrigendum",
            version=1,
            recruitment_id=notice.id,
            position_id=notice.id,
            title=f"{notice.code} · Demonstration corrigendum",
            authority=notice.issuer,
            provenance="SYNTHETIC",
            publication_date=notice.revised,
            reviewed_on=notice.revised,
            page_count=1,
        )
        docs.append(age_source)

    def cite(
        code: str,
        doc: Document,
        page: int,
        locator: str,
        excerpt: str,
        status: Verification = Verification.REVIEWED,
    ) -> Citation:
        return Citation(
            id=f"{notice.id}-{code}",
            document_id=doc.id,
            document_version=doc.version,
            page=page,
            locator=locator,
            excerpt=excerpt,
            verification=status,
        )

    age = cite(
        "age-rev" if edition == "revision" else "age",
        age_source,
        1,
        "§2 · Age band",
        f"Age on 1 July 2026 is 18–{maximum} years inclusive. The fictional reserved band "
        f"extends the upper limit to {maximum + 3} only for a confirmed reserved vacancy."
        + (
            " This clause replaces §2 of the original fixture only."
            if edition == "revision"
            else ""
        ),
    )
    qualification = cite(
        "qualification",
        docs[0],
        2,
        "§3 · Minimum qualification",
        f"A recognized {notice.credential.lower()} must be awarded by "
        f"{notice.closes:%d %B %Y}, the fictional application deadline.",
    )
    window = cite(
        "window",
        docs[0],
        1,
        "§1 · Application window",
        f"Applications open on {notice.opened:%d %B %Y} and close at 23:59 IST on "
        f"{notice.closes:%d %B %Y}. The opening hour is unspecified.",
    )
    review = cite(
        "review",
        docs[0],
        2,
        "§4 · Document review",
        "The fictional board must confirm original documents and complete the applicable "
        "post-specific verification, including medical evidence for the rail role.",
        Verification.PENDING,
    )

    def age_band(upper: int) -> Bounds:
        return Bounds(first=date(2025 - upper, 7, 2), last=date(2008, 7, 1))

    root = GroupRule(
        id="demo-screening",
        type="all",
        requirement="Demonstration screening",
        children=(
            BirthWindowRule(
                id="age",
                version=2 if edition == "revision" else 1,
                type="dob_window",
                requirement="Age at the reference date",
                evidence_ids=(age.id,),
                verification=Verification.REVIEWED,
                reference_date=AGE_CUTOFF,
                scheme="DEMO",
                open_group="OPEN",
                windows={"OPEN": age_band(maximum), "RESERVED": age_band(maximum + 3)},
            ),
            QualificationRule(
                id="qualification",
                type="qualification",
                requirement=notice.credential,
                evidence_ids=(qualification.id,),
                verification=Verification.REVIEWED,
                kind=notice.kind,
                disciplines=frozenset({notice.discipline}),
                deadline=notice.closes,
            ),
            ManualRule(
                id="document-review",
                type="manual",
                attribute="document review",
                requirement="Document and post-specific checks",
                reason="Independent evidence needed.",
                evidence_ids=(review.id,),
                verification=Verification.PENDING,
            ),
        ),
    )
    rules = RuleSet(
        schema_version=1,
        recruitment_id=notice.id,
        position_id=notice.id,
        snapshot_version=edition,
        coverage_complete=False,
        coverage_gaps=("Independent, post-specific document review.",),
        root=root,
    )
    return Bundle(
        title=notice.title,
        historic_notice=True,
        documents=tuple(docs),
        rules=rules,
        citations=(window, age, qualification, review),
        application_window=ApplicationWindow(
            opens_on=notice.opened,
            closes_at=datetime.combine(
                notice.closes,
                datetime.min.time(),
                IST,
            ).replace(hour=23, minute=59),
            evidence_id=window.id,
            time_zone_basis="Fictional schedule, IST",
        ),
    )


NOTICES_BY_ID = {notice.id: notice for notice in NOTICES}
BUNDLES = {
    notice.id: {"original": build(notice, edition="original")}
    | ({"revision": build(notice, edition="revision")} if notice.revised else {})
    for notice in NOTICES
}


def catalog() -> list[dict]:
    result = []
    for notice in NOTICES:
        first = BUNDLES[notice.id]["original"]
        editions = [
            {
                "id": edition,
                "title": "Age corrigendum" if edition == "revision" else "Original notice",
                "date": notice.revised if edition == "revision" else notice.issued,
                "change": "Extends the upper age band by three years. Other fixture clauses stay in force."
                if edition == "revision"
                else "Establishes the age, qualification and application terms.",
                "age_citation": next(
                    cite.id for cite in bundle.citations if cite.locator.startswith("§2")
                ),
            }
            for edition, bundle in BUNDLES[notice.id].items()
        ]
        result.append(
            {
                "id": notice.id,
                "title": notice.title,
                "issuer": notice.issuer,
                "code": notice.code,
                "track": notice.track,
                "summary": notice.summary,
                "qualification": notice.credential,
                "mode": "SYNTHETIC",
                "availability": application_availability(
                    first.application_window, first.evidence(), REPLAY
                ).state,
                "opens_on": notice.opened,
                "closes_on": notice.closes,
                "age_reference": AGE_CUTOFF,
                "editions": editions,
                "citations": list(
                    dict.fromkeys(
                        citation.id
                        for bundle in BUNDLES[notice.id].values()
                        for citation in bundle.citations
                    )
                ),
            }
        )
    return result
