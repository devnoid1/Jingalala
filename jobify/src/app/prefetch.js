/**
 * Warm what the next screen needs before it is asked for.
 *
 * A screen's code (its lazy chunk) and its first data used to start only AFTER the route rendered: download the chunk,
 * mount, then request the data. Starting both earlier (as soon as auth is ready, on idle, or on hover) takes those
 * steps off the critical path. Every call is a no-op if already done, and failures are ignored: it is only a head start.
 */
const chunks = {
  jobs: () => import("./pages/JobsPage.jsx"),
  resume: () => import("./pages/ResumePage.jsx"),
  applications: () => import("./pages/ApplicationsPage.jsx"),
  founders: () => import("./pages/FoundersPage.jsx"),
  contacts: () => import("./pages/ContactsPage.jsx"),
  portfolio: () => import("./pages/PortfolioPage.jsx"),
  referrals: () => import("./pages/ReferralsPage.jsx"),
  interview: () => import("./pages/InterviewPage.jsx"),
};

export function prefetchRoute(name, { data = true } = {}) {
  chunks[name]?.().catch(() => {});
  if (data && name === "jobs") import("../services/jobService.js").then((m) => m.jobService.prefetchDefaults()).catch(() => {});
}

/** The two most-used screens' code, once the app has gone idle. */
export function prefetchWhenIdle() {
  const idle = window.requestIdleCallback || ((fn) => setTimeout(fn, 1500));
  const cancel = window.cancelIdleCallback || clearTimeout;
  const id = idle(() => { prefetchRoute("jobs", { data: false }); prefetchRoute("resume", { data: false }); });
  return () => cancel(id);
}
