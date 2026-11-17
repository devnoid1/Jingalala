"""Moved to src/core/database.py. New code imports `src.core.database`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.database`
and `src.core.database` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core import database as _moved

sys.modules[__name__] = _moved
