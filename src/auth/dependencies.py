"""Moved to src/core/auth/dependencies.py. New code imports `src.core.auth.dependencies`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.auth.dependencies`
and `src.core.auth.dependencies` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core.auth import dependencies as _moved

sys.modules[__name__] = _moved
