/**
 * Auth contract. Real authentication is Supabase Auth (see lib/SupabaseRoot.jsx, mounted by AuthGate).
 * This module only normalises the Supabase user into Jingalala's User shape and defines the
 * DEMO user used by the open /demo/* workspace (which performs no authentication).
 *
 * User:         { id, name, email, avatar?, source: "account" | "demo" }
 * Subscription: { plan: "pro" | null, interval: "monthly" | "yearly", status: "none" | "demo" | "pending_backend", credits }
 *   Subscription is stored locally until the backend exposes it; frontend flags are NOT authorization.
 */
export const DEMO_USER = {
  id: "demo_user",
  name: "Alex Demo",
  email: "alex@demo.jingalala.example",
  avatar: null,
  source: "demo",
};

export const fromAuthUser = (u) => {
  if (!u) return null;
  const meta = u.user_metadata || {};
  return {
    id: u.id,
    name: meta.full_name || meta.name || u.email || "Jingalala user",
    email: u.email || "",
    avatar: meta.avatar_url || meta.picture || null,
    source: "account",
  };
};
