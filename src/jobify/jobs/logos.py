"""Company logos on the Jobs page: the cheap, request-time half.

`logos_for(db, names)` is what the Jobs list and the job modal call: one indexed query for the employers on screen,
returning `{company_key: https logo url}` for the ones a logo was found for. Everything that fetches (job boards, sites,
images) lives in `logo_enrich.py`, an offline batch the API never imports, because it loads httpx and bs4.

Only an exact employer-name match gets a logo (`company_key`: case, punctuation, spacing and one legal suffix ignored, the
same rule the Founders match uses), so a stranger's logo is never shown for a similarly named company. No logo means the
UI shows the employer's initial, as before.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from src.core.models import CompanyLogo
from src.jobify.founders.service import (  # one definition of "the same employer name"
    _core_name,
    _squash,
)

KEY_MAX = 200


def company_key(name: str | None) -> str:
    """"Stripe, Inc." -> "stripe". "" when nothing usable is left."""
    return _squash(_core_name(name or ""))[:KEY_MAX]


def logos_for(db: Session, names: Iterable[str | None]) -> dict[str, str]:
    """{company_key: logo url} for the employers in `names` that have one. One query, however many names."""
    keys = {k for k in (company_key(n) for n in names) if k}
    if not keys:
        return {}
    rows = (db.query(CompanyLogo.company_key, CompanyLogo.logo_url)
            .filter(CompanyLogo.company_key.in_(keys), CompanyLogo.status == "found", CompanyLogo.logo_url.isnot(None))
            .all())
    return {k: u for k, u in rows if u and u.startswith("https://")}
