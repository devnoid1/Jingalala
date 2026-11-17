"""Moved to src/core/auth/account_deletion.py. New code imports `src.core.auth.account_deletion`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.auth.account_deletion`
and `src.core.auth.account_deletion` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core.auth import account_deletion as _moved

sys.modules[__name__] = _moved
