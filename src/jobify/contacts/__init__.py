"""Jobify Contacts & Enterprise Directory feature package.

Provides directory access to multi-sector enterprise employers (FMCG, Quick Commerce,
BFSI, Manufacturing, Construction & Materials Testing, Nifty 500, S&P 500) and
discovery of HR heads and senior functional department managers, plus speculative/proactive
outreach drafting when roles are not yet publicly posted.
"""

from .router import router

__all__ = ["router"]
