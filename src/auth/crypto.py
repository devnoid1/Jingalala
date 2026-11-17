"""Moved to src/core/auth/crypto.py. New code imports `src.core.auth.crypto`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.auth.crypto`
and `src.core.auth.crypto` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core.auth import crypto as _moved

sys.modules[__name__] = _moved
