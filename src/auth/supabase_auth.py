"""Moved to src/core/auth/supabase_auth.py. New code imports `src.core.auth.supabase_auth`.

This alias keeps the old path working: it puts the moved module in sys.modules under this name too, so `src.auth.supabase_auth`
and `src.core.auth.supabase_auth` are the SAME module object (one copy of its state; patching either name patches both)."""

import sys

from src.core.auth import supabase_auth as _moved

sys.modules[__name__] = _moved
