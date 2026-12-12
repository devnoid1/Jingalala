"""Source-reviewed non-tech employer groups and dated India opening evidence."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from functools import cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, model_validator

_DIRECTORY_FILE = Path(__file__).with_name("nontech_verified.json")
BoardSlug = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]+$")]
PostingId = Annotated[str, Field(pattern=r"^[0-9]+$")]


class DecisionMaker(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1)
    title: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    source_url: HttpUrl
    checked_on: date


class OpeningEvidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: PostingId
    title: str = Field(min_length=1)
    location: str = Field(min_length=1)
    url: HttpUrl
    published_at: datetime
    checked_on: date


class DirectoryCompany(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1)
    domain: str = Field(pattern=r"^[a-z0-9.-]+\.[a-z]{2,}$")
    sector_code: str = Field(min_length=1)
    sector: str = Field(min_length=1)
    sub_sector: str = Field(min_length=1)
    source_url: HttpUrl
    verified_on: date
    careers_url: HttpUrl
    ats_platform: Literal["smartrecruiters"]
    ats_slug: BoardSlug
    country: Literal["IN"]
    decision_makers: tuple[DecisionMaker, ...] = Field(min_length=1)
    openings: tuple[OpeningEvidence, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def verify_board_links(self) -> DirectoryCompany:
        slug = self.ats_slug.casefold()
        if (self.careers_url.scheme != "https" or self.careers_url.host != "careers.smartrecruiters.com"
                or (self.careers_url.path or "").strip("/").casefold() != slug):
            raise ValueError("Career page must be the reviewed employer board")
        for opening in self.openings:
            parts = (opening.url.path or "").strip("/").split("/")
            if (opening.url.scheme != "https" or opening.url.host != "jobs.smartrecruiters.com"
                    or len(parts) != 2 or parts[0].casefold() != slug
                    or parts[1].split("-", 1)[0] != opening.source_id):
                raise ValueError("Opening must link to its employer board and posting ID")
        return self

    def to_dict(self) -> dict:
        return {
            **self.model_dump(mode="json", exclude={"decision_makers", "ats_slug"}),
            "key_roles": [opening.title for opening in self.openings],
        }


@cache
def get_all_directory_companies() -> tuple[DirectoryCompany, ...]:
    companies = TypeAdapter(tuple[DirectoryCompany, ...]).validate_json(_DIRECTORY_FILE.read_bytes())
    if len({company.domain.removeprefix("www.") for company in companies}) != len(companies):
        raise ValueError("Duplicate canonical domains in the reviewed employer directory")
    if len({opening.source_id for company in companies for opening in company.openings}) != sum(
        len(company.openings) for company in companies
    ):
        raise ValueError("Duplicate posting IDs in the reviewed employer directory")
    return companies


def get_sector_counts() -> dict[str, int]:
    return dict(Counter(company.sector for company in get_all_directory_companies()))


def search_directory(query: str = "", sector: str | None = None, ats_platform: str | None = None) -> list[DirectoryCompany]:
    """Search reviewed groups by employer, sector, or evidenced opening title."""
    term = query.strip().casefold()
    sector_key = (sector or "").strip().casefold()
    platform = (ats_platform or "").strip().casefold()
    out = []
    for company in get_all_directory_companies():
        if sector_key and sector_key != company.sector_code and sector_key not in f"{company.sector} {company.sub_sector}".casefold():
            continue
        if platform and platform != company.ats_platform:
            continue
        fields = [company.name, company.domain, company.sector, company.sub_sector, *(j.title for j in company.openings)]
        if term in " ".join(fields).casefold():
            out.append(company)
    return out
