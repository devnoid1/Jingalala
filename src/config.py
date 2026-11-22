"""Moved to src/core/config.py. New code imports `src.core.config`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.config`
and `src.core.config` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core import config as _moved

sys.modules[__name__] = _moved
