"""Moved to src/core/observability.py. New code imports `src.core.observability`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.observability`
and `src.core.observability` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core import observability as _moved

sys.modules[__name__] = _moved
