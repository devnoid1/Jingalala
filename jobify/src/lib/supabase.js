import { createClient } from "@supabase/supabase-js";
import { env } from "../config/env.js";

/** True when this build knows which Supabase project to sign in with. */
export const hasAuthConfig = Boolean(env.supabaseUrl && env.supabaseAnonKey);

let client;
/**
 * The one Supabase client (sign-in only). PKCE keeps tokens out of the URL; the session is stored by the SDK and
 * refreshed automatically, so always ask it for the token per request (see getAccessToken) and never copy it elsewhere.
 */
export const supabase = () =>
  (client ||= createClient(env.supabaseUrl, env.supabaseAnonKey, {
    auth: { flowType: "pkce", persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
  }));

export const getAccessToken = async () => {
  if (!hasAuthConfig) return null;
  const { data } = await supabase().auth.getSession();
  return data.session?.access_token ?? null;
};
