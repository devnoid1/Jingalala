"""Moved to src/core/models/. New code imports `src.core.models`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.models`
and `src.core.models` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core import models as _moved

sys.modules[__name__] = _moved
