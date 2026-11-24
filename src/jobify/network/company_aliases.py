"""Company-published name pairs used only for explicit alias searches."""

from dataclasses import dataclass

from src.core.models.network import fold_contact_search


@dataclass(frozen=True)
class CompanyNames:
    abbreviation: str
    full_name: str
    source_url: str

    @property
    def search_names(self) -> tuple[str, str]:
        return fold_contact_search(self.abbreviation), fold_contact_search(self.full_name)


GROUPS = (
    CompanyNames("IBM", "International Business Machines Corporation", "https://www.ibm.com/legal/copyright-trademark"),
    CompanyNames("TCS", "Tata Consultancy Services",
                 "https://www.tcs.com/who-we-are/newsroom/press-release/tcs-launches-indias-first-lights-out-factory-lab-advance-ai-first-manufacturing"),
)
BY_NAME = {name: group for group in GROUPS for name in group.search_names}
