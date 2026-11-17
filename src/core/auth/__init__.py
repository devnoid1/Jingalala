"""Who is calling, and what they may reach.

  supabase_auth     verifies a Supabase session token (JWKS, ES256) and finds or creates the matching User
  dependencies      the FastAPI dependencies every route uses: current user, the public-path allow-list, the
                    production route policy (non-admins reach only CUSTOMER_ROUTE_MODULES), require_admin
  jwt_handler       the older HS256 tokens (admin/legacy only)
  crypto            password hashing and token encryption (Fernet) for stored OAuth refresh tokens
  account_deletion  "delete my account": walks every table that points at the user

Flow: a request's `Authorization: Bearer <token>` -> dependencies.enforce_auth_unless_public -> supabase_auth
-> a User row -> the route. Public paths (health, webhooks, the OAuth callback, a published portfolio) are listed
in dependencies.is_public_path and must never return private data.
"""
