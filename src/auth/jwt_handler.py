"""Moved to src/core/auth/jwt_handler.py. New code imports `src.core.auth.jwt_handler`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.auth.jwt_handler`
and `src.core.auth.jwt_handler` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core.auth import jwt_handler as _moved

sys.modules[__name__] = _moved
