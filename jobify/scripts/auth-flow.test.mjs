import test from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_AFTER_SIGN_IN, authErrorMessage, reasonMessage, returnedAuthError, safeRedirect, signInUrl, stripAuthParams } from "../src/lib/authFlow.js";

test("safeRedirect keeps same-origin paths and refuses everything else", () => {
  assert.equal(safeRedirect("/app/jobs?job=job_1"), "/app/jobs?job=job_1");
  assert.equal(safeRedirect("/checkout?plan=pro&interval=once"), "/checkout?plan=pro&interval=once");
  for (const bad of ["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "app/jobs", "", null, undefined, 42, "/a\nb", "/" + "x".repeat(600)]) {
    assert.equal(safeRedirect(bad), DEFAULT_AFTER_SIGN_IN, String(bad));
  }
  assert.equal(safeRedirect("//x", "/"), "/");
});

test("stripAuthParams removes OAuth parameters and keeps the rest", () => {
  assert.equal(stripAuthParams("?job=j1&error=access_denied&error_description=x&code=abc&state=s"), "?job=j1");
  assert.equal(stripAuthParams("?code=1"), "");
  assert.equal(stripAuthParams(""), "");
});

test("authErrorMessage gives a plain sentence and never repeats provider text", () => {
  assert.match(authErrorMessage("access_denied"), /cancelled/i);
  assert.match(authErrorMessage("OAuth state expired"), /expired/i);
  assert.match(authErrorMessage("TypeError: Failed to fetch"), /connection/i);
  assert.match(authErrorMessage("Error getting user email from external provider"), /couldn’t be used/);
  const hostile = "Call +1-555-0100 now to unlock your account";
  assert.equal(authErrorMessage(hostile), "Sign-in didn’t complete. Try again.");
  assert.ok(!authErrorMessage(hostile).includes("555"));
  assert.equal(authErrorMessage(""), "");
  assert.equal(authErrorMessage(null), "");
});

test("reasonMessage knows only the reasons we send", () => {
  assert.match(reasonMessage("expired"), /session ended/i);
  assert.equal(reasonMessage("<script>"), "");
  assert.equal(reasonMessage(undefined), "");
});

test("signInUrl returns the visitor to where they were, without OAuth parameters", () => {
  assert.equal(signInUrl({ from: "/app/jobs" }), "/signin?redirect_to=%2Fapp%2Fjobs");
  assert.equal(signInUrl({ from: "/app/jobs?job=job_1" }), "/signin?redirect_to=%2Fapp%2Fjobs%3Fjob%3Djob_1");
  assert.equal(signInUrl({ from: "/app/resume?error=access_denied&error_description=nope", error: "access_denied" }),
    "/signin?redirect_to=%2Fapp%2Fresume&error_description=access_denied");
  assert.equal(signInUrl({ from: "/app/jobs", reason: "expired" }), "/signin?redirect_to=%2Fapp%2Fjobs&reason=expired");
  assert.equal(signInUrl({ from: "https://evil.example/x" }), "/signin");
  assert.equal(signInUrl({}), "/signin");
  assert.equal(signInUrl({ from: "/plans", mode: "signup" }), "/signin?mode=signup&redirect_to=%2Fplans");
});

test("returnedAuthError reads the error from a query string", () => {
  assert.equal(returnedAuthError("?error=access_denied"), "access_denied");
  assert.equal(returnedAuthError("?error=x&error_description=Denied"), "x");
  assert.equal(returnedAuthError("?error_description=Denied"), "Denied");
  assert.equal(returnedAuthError("?job=1"), "");
});
