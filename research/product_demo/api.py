"""Serve the synthetic, read-only demonstration on its own loopback app."""

import json
import logging
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import ConfigDict, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from niyuktilens.engine import evaluate
from niyuktilens.evidence import Bundle, EvidenceReference
from niyuktilens.models import Candidate, Category, Decision, Model, Qualification

from .fixtures import AGE_CUTOFF, BUNDLES, NOTICES_BY_ID, REPLAY, catalog

ASSETS = Path(__file__).with_name("web")
MAX_BODY = 2_048
LOGGER = logging.getLogger(__name__)

AGE_OPTIONS = tuple(range(17, 41))
QUALIFICATIONS = {
    "mechanical": ("DEGREE", "MECHANICAL", "Mechanical engineering degree"),
    "civil": ("DIPLOMA", "CIVIL", "Civil engineering diploma"),
    "records": ("DEGREE", "RECORDS", "Records management degree"),
    "electrical": ("ITI", "ELECTRICAL", "Electrical ITI"),
}
PROFILES = {
    "review": {
        "title": "Profile A · age-band example",
        "age": 31,
        "category": "OPEN",
        "qualification": "mechanical",
        "award": "by-cutoff",
    },
    "boundary": {
        "title": "Profile B · boundary example",
        "age": 18,
        "category": "OPEN",
        "qualification": "civil",
        "award": "by-cutoff",
    },
    "missing": {
        "title": "Profile C · incomplete evidence",
        "age": None,
        "category": None,
        "qualification": None,
        "award": None,
    },
}

VERIFICATION = {
    "baseline": "42e6c3164e5fa5219d03c2c6e9a1d232b40fe003",
    "verified_on": "2026-12-09",
    "tests": 395,
    "development_scenarios": 38,
    "reconciled_citations": 789,
    "historical_clauses": 199,
    "open_material": 197,
    "human_holdouts": 52,
    "official_approvals": 0,
    "rrb_pdf_count": 0,
    "production": "NO-GO",
    "sealed_experiment": "NO-GO",
}


class DemoRequest(Model):
    model_config = ConfigDict(strict=True)

    notice: Literal["rail-operations", "infrastructure", "public-records"]
    edition: Literal["original", "revision", "compare"]
    age: int | None = None
    category: Literal["OPEN", "RESERVED", "RESERVED_OPEN"] | None = None
    qualification: Literal["mechanical", "civil", "records", "electrical"] | None = None
    award: Literal["by-cutoff", "after-cutoff"] | None = None

    @model_validator(mode="after")
    def check_demo_values(self) -> "DemoRequest":
        if self.age is not None and self.age not in AGE_OPTIONS:
            raise ValueError("Select a listed simulated age")
        if self.qualification is None and self.award is not None:
            raise ValueError("Select a simulated qualification before its timing")
        return self

    def candidate(self) -> Candidate:
        group = None
        if self.category is not None:
            group = Category(
                scheme="DEMO",
                group="OPEN" if self.category == "OPEN" else "RESERVED",
                vacancy="RESERVED" if self.category == "RESERVED" else "OPEN",
                applicability_confirmed=True,
            )
        qualifications = None
        if self.qualification:
            kind, discipline, _ = QUALIFICATIONS[self.qualification]
            cutoff = NOTICES_BY_ID[self.notice].closes
            awarded = (
                None
                if self.award is None
                else cutoff + timedelta(days=1 if self.award == "after-cutoff" else 0)
            )
            qualifications = (
                Qualification(
                    kind=kind,
                    discipline=discipline,
                    status="COMPLETED" if awarded else None,
                    completed_on=awarded,
                    recognized=True,
                ),
            )
        return Candidate(
            dob=None if self.age is None else date(AGE_CUTOFF.year - self.age, 7, 1),
            category=group,
            other_age_relaxation=False,
            qualifications=qualifications,
        )


def unique_members(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON members")
    return fields


def bundle_digest(bundle: Bundle) -> str:
    return sha256(bundle.model_dump_json().encode("utf-8")).hexdigest()


FIXTURE_PINS = MappingProxyType(
    {
        ("rail-operations", "original"): (
            "48b3a27845acd7f9f8ebdde76a8c77dd419eab67d19b2113de14be2669af4495"
        ),
        ("rail-operations", "revision"): (
            "5c9b6e41516e2bddf81134395a0c73fb8daaa38c389332de2a8fec57bf91388d"
        ),
        ("infrastructure", "original"): (
            "abda1a8d327911d3caecb6d534a76657506b72b6f336214f9972336dea214a64"
        ),
        ("public-records", "original"): (
            "8cf5cc2d0149bc6e0db370ad409cc3ae2aaa9bd06856858e81a938acfc2b7c7e"
        ),
    }
)


def checked_bundle(notice_id: str, edition: str) -> Bundle:
    key = (notice_id, edition)
    pin = FIXTURE_PINS.get(key)
    if pin is None:
        raise HTTPException(404, "That demonstration edition does not exist.")
    bundle = BUNDLES.get(notice_id, {}).get(edition)
    notice = NOTICES_BY_ID[notice_id]
    publication = notice.revised if edition == "revision" else notice.issued
    if (
        bundle is None
        or not bundle.synthetic
        or bundle.rules.coverage_complete
        or (bundle.rules.recruitment_id, bundle.rules.position_id, bundle.rules.snapshot_version)
        != (notice_id, notice_id, edition)
        or publication is None
        or publication >= REPLAY.date()
        or not any(document.publication_date == publication for document in bundle.documents)
        or any(
            document.publication_date is None or document.publication_date > publication
            for document in bundle.documents
        )
        or bundle_digest(bundle) != pin
    ):
        raise HTTPException(503, "Demonstration fixture is temporarily unavailable.")
    return bundle


def checked_notice(
    notice_id: str,
) -> tuple[dict[str, Bundle], dict[str, tuple[str, EvidenceReference]]]:
    bundles = {}
    references: dict[str, tuple[str, EvidenceReference]] = {}
    for notice, edition in FIXTURE_PINS:
        if notice != notice_id:
            continue
        bundle = checked_bundle(notice, edition)
        bundles[edition] = bundle
        for citation_id, reference in bundle.evidence().items():
            # Unamended clauses retain the source edition where they first appeared.
            _, established = references.setdefault(citation_id, (edition, reference))
            if not citation_id.startswith(notice_id + "-") or established != reference:
                raise HTTPException(503, "Demonstration citation scope is temporarily unavailable.")
    return bundles, references


def citation_metadata(notice_id: str, edition: str, reference: EvidenceReference) -> dict:
    return {
        "id": reference.id,
        "notice": notice_id,
        "edition": edition,
        "document_id": reference.document_id,
        "document": reference.document_title,
        "document_version": reference.document_version,
        "page": reference.page,
        "locator": reference.locator,
        "status": "Fixture checked" if reference.verification == "REVIEWED" else "Review required",
    }


async def read_demo_request(request: Request) -> DemoRequest:
    if (
        request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        != "application/json"
    ):
        raise HTTPException(415, "Send the simulated profile as JSON.")
    origin = request.headers.get("origin")
    if origin is not None and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Assessment requests must come from this demo.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise HTTPException(413, "The simulated profile exceeds the request limit.")
        body.extend(chunk)
    try:
        return DemoRequest.model_validate(json.loads(body, object_pairs_hook=unique_members))
    except (ValueError, RecursionError):
        raise HTTPException(422, "Choose only the listed demonstration values.") from None


def evaluate_demo(profile: DemoRequest) -> dict:
    selected = ("original", "revision") if profile.edition == "compare" else (profile.edition,)
    if any((profile.notice, edition) not in FIXTURE_PINS for edition in selected):
        raise HTTPException(404, "That demonstration edition does not exist.")
    bundles, _ = checked_notice(profile.notice)
    candidate = profile.candidate()
    outcomes = []
    for version in selected:
        bundle = bundles[version]
        report = evaluate(bundle, candidate, clock=REPLAY)
        if report.decision is not Decision.NEEDS_VERIFICATION:
            raise HTTPException(503, "Demonstration assessment is unavailable.")
        outcomes.append(
            {
                "edition": version,
                "checks": [
                    {
                        "id": check.rule_id,
                        "requirement": check.requirement,
                        "version": check.rule_version,
                        "outcome": check.outcome,
                        "explanation": check.explanation,
                        "reason": check.reason,
                        "fixture_checked": check.evidence_complete,
                        "citations": [ref.id for ref in check.evidence],
                    }
                    for check in report.trace.children
                ],
                "coverage_gaps": report.coverage_gaps,
                "availability": report.availability.state,
            }
        )
    return {
        "mode": "SYNTHETIC",
        "notice": profile.notice,
        "as_of": REPLAY.isoformat(),
        "decision": "NEEDS_VERIFICATION",
        "production_authorized": False,
        "versions": outcomes,
    }


def create_app() -> FastAPI:
    app = FastAPI(
        title="NiyuktiLens demonstration", docs_url=None, redoc_url=None, openapi_url=None
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def response_headers(request: Request, call_next) -> Response:
        try:
            response = await call_next(request)
        except Exception as error:
            LOGGER.error("demo_request_failed exception_class=%s", type(error).__name__)
            response = JSONResponse({"detail": "Demonstration request failed."}, status_code=500)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Content-Security-Policy": (
                    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                    "connect-src 'self'; font-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
                ),
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "X-Robots-Tag": "noindex, nofollow",
            }
        )
        return response

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(ASSETS / "index.html", media_type="text/html")

    @app.get("/assets/{name}")
    def asset(name: str) -> FileResponse:
        types = {"app.js": "application/javascript", "styles.css": "text/css"}
        if name not in types:
            raise HTTPException(404, "Demo asset unavailable.")
        return FileResponse(ASSETS / name, media_type=types[name])

    @app.get("/api/demo/catalog")
    def read_catalog() -> dict:
        if {
            (notice, edition) for notice, editions in BUNDLES.items() for edition in editions
        } != FIXTURE_PINS.keys():
            raise HTTPException(503, "Demonstration catalog is temporarily unavailable.")
        references_by_notice = {notice: checked_notice(notice)[1] for notice in NOTICES_BY_ID}
        notices = catalog()
        for notice in notices:
            notice["citation_refs"] = {
                citation_id: citation_metadata(notice["id"], edition, reference)
                for citation_id, (edition, reference) in references_by_notice[notice["id"]].items()
            }
        return {
            "mode": "SYNTHETIC",
            "as_of": REPLAY,
            "notices": notices,
            "presets": PROFILES,
            "ages": AGE_OPTIONS,
            "qualifications": {key: value[2] for key, value in QUALIFICATIONS.items()},
        }

    @app.get("/api/demo/sources/{citation_id}")
    def read_source(citation_id: str) -> dict:
        notice = next((item for item in NOTICES_BY_ID if citation_id.startswith(item + "-")), None)
        if notice is None:
            raise HTTPException(404, "Demonstration citation unavailable.")
        _, references = checked_notice(notice)
        if citation_id not in references:
            raise HTTPException(404, "Demonstration citation unavailable.")
        edition, reference = references[citation_id]
        return {
            "mode": "SYNTHETIC",
            **citation_metadata(notice, edition, reference),
            "excerpt": reference.excerpt,
        }

    @app.get("/api/demo/verification")
    def read_verification() -> dict:
        return VERIFICATION

    @app.get("/api/demo/approval")
    def read_approval() -> dict:
        return {
            "mode": "READ_ONLY_DEMO",
            "approval_enabled": False,
            "approved": 0,
            "requirements": [
                "Admit the exact issuer document and record its digest.",
                "Verify the physical page, exact clause, date and scope.",
                "Resolve the complete requirement and amendment inventory.",
                "Obtain scoped authorization from a named independent human reviewer.",
            ],
        }

    @app.post("/api/demo/assessment")
    async def assess(request: Request) -> JSONResponse:
        result = evaluate_demo(await read_demo_request(request))
        return JSONResponse(result)

    return app
