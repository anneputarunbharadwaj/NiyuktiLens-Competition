from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from .models import CivilDate, Identifier, Model, Page, RuleSet, ShortText, Verification, Version

OFFICIAL_HOSTS = frozenset({"www.rrbcdg.gov.in", "www.rrbbbs.gov.in", "rrbbhopal.gov.in"})


class Document(Model):
    id: Identifier
    version: Version
    recruitment_id: Identifier
    position_id: Identifier
    title: ShortText
    authority: ShortText
    provenance: Literal["OFFICIAL_PAGE_REVIEWED", "OFFICIAL_BYTES_REVIEWED", "SYNTHETIC"]
    source_url: HttpUrl | None = None
    publication_date: CivilDate | None = None
    reviewed_on: CivilDate
    page_count: Page
    sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    byte_count: Annotated[int, Field(strict=True, gt=0, le=30_000_000)] | None = None

    @model_validator(mode="after")
    def validate_provenance(self) -> Self:
        url = self.source_url
        if self.provenance == "SYNTHETIC":
            if url is not None:
                raise ValueError("Synthetic fixtures cannot claim an official URL")
        elif (
            url is None
            or url.scheme != "https"
            or url.host not in OFFICIAL_HOSTS
            or url.username is not None
            or url.password is not None
            or url.port != 443
            or url.fragment is not None
            or self.publication_date is None
        ):
            raise ValueError(
                "Official documents require a listed HTTPS origin and publication date"
            )
        has_bytes = self.sha256 is not None and self.byte_count is not None
        if (self.provenance == "OFFICIAL_BYTES_REVIEWED") != has_bytes or (
            (self.sha256 is None) != (self.byte_count is None)
        ):
            raise ValueError("Byte-reviewed provenance requires both hash and byte count")
        if self.publication_date is not None and self.reviewed_on < self.publication_date:
            raise ValueError("Review date precedes publication")
        return self


class Citation(Model):
    id: Identifier
    document_id: Identifier
    document_version: Version
    page: Page
    locator: ShortText
    excerpt: ShortText
    verification: Verification


class EvidenceReference(Citation):
    document_title: ShortText
    document_sha256: str | None
    source_url: HttpUrl | None
    provenance: Literal["OFFICIAL_PAGE_REVIEWED", "OFFICIAL_BYTES_REVIEWED", "SYNTHETIC"]


class ApplicationWindow(Model):
    opens_on: CivilDate
    closes_at: AwareDatetime
    evidence_id: Identifier
    time_zone_basis: ShortText

    @model_validator(mode="after")
    def validate_schedule(self) -> Self:
        if (
            self.closes_at.date() < self.opens_on
            or self.closes_at.second != 0
            or self.closes_at.microsecond != 0
            or self.closes_at.utcoffset() != timedelta(hours=5, minutes=30)
        ):
            raise ValueError("Use a closing minute on or after opening, in IST")
        return self


class Bundle(Model):
    title: ShortText
    historic_notice: Literal[True]
    documents: Annotated[tuple[Document, ...], Field(min_length=1, max_length=16)]
    citations: Annotated[tuple[Citation, ...], Field(max_length=128)]
    rules: RuleSet
    application_window: ApplicationWindow | None = None

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        keys = {(item.id, item.version): item for item in self.documents}
        if len(keys) != len(self.documents):
            raise ValueError("Document version keys must be unique")
        if len({citation.id for citation in self.citations}) != len(self.citations):
            raise ValueError("Citation IDs must be unique")
        if self.application_window is not None and self.application_window.evidence_id not in {
            item.id for item in self.citations
        }:
            raise ValueError("The application window requires a source citation")
        if len({item.provenance == "SYNTHETIC" for item in self.documents}) != 1:
            raise ValueError("Synthetic and official evidence cannot share a decision snapshot")
        if any(
            (item.recruitment_id, item.position_id)
            != (self.rules.recruitment_id, self.rules.position_id)
            for item in self.documents
        ):
            raise ValueError("A document must belong to the snapshot's recruitment and post")
        for citation in self.citations:
            document = keys.get((citation.document_id, citation.document_version))
            if document is None or citation.page > document.page_count:
                raise ValueError(
                    f"Citation {citation.id} does not match a document version and page"
                )
        return self

    @property
    def synthetic(self) -> bool:
        return all(item.provenance == "SYNTHETIC" for item in self.documents)

    def evidence(self) -> dict[str, EvidenceReference]:
        documents = {(item.id, item.version): item for item in self.documents}
        result: dict[str, EvidenceReference] = {}
        for citation in self.citations:
            item = documents[citation.document_id, citation.document_version]
            result[citation.id] = EvidenceReference(
                **citation.model_dump(),
                document_title=item.title,
                document_sha256=item.sha256,
                source_url=item.source_url,
                provenance=item.provenance,
            )
        return result
