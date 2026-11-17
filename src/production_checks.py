"""Moved to src/core/production_checks.py. New code imports `src.core.production_checks`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.production_checks`
and `src.core.production_checks` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core import production_checks as _moved

sys.modules[__name__] = _moved
