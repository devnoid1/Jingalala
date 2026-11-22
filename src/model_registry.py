"""Moved to src/core/model_registry.py. New code imports `src.core.model_registry`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.model_registry`
and `src.core.model_registry` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core import model_registry as _moved

sys.modules[__name__] = _moved
