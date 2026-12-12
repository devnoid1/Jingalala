import React, { Suspense, lazy, useEffect, useRef, useState } from "react";
import { NavLink, Navigate, Outlet, Link, useLocation } from "react-router-dom";
import { FileText, Briefcase, LayoutPanelTop, Users, AppWindow, Gift, MessageSquareQuote, Network, PanelLeft, Menu, ChevronsUpDown, LogOut, CreditCard, ArrowLeftRight, ExternalLink, Building2 } from "lucide-react";
import { useApp } from "./AppProvider.jsx";
import { useWelcomeGate, welcomeUrl } from "../lib/welcomeGate.js";
import { plansReasonFor } from "../lib/checkoutReturn.js";
import { returnedAuthError, signInUrl } from "../lib/authFlow.js";
import { prefetchRoute, prefetchWhenIdle } from "./prefetch.js";
import { Avatar, Notice, Skeleton, ToastViewport, initialsOf } from "./ui.jsx";
import { cn } from "../lib/utils.js";
import { fmtNumber } from "../lib/format.js";
import { POLICY } from "../data/business.js";
import Logo from "../components/Logo.jsx";
import { SIGNUP_PATH } from "../data/routes.js";
import { openAnalyticsSettings } from "../components/AnalyticsControls.jsx";
import { isAnalyticsConfigured } from "../lib/analytics.js";
import { env, hasApi } from "../config/env.js";

// The help assistant is a small chat panel in the corner. Lazy, so the dashboard shell stays as light as before.
const HelpAssistant = lazy(() => import("./HelpAssistant.jsx"));

const CAREER = [
  { to: "resume", label: "Resume", icon: FileText },
  { to: "jobs", label: "Jobs", icon: Briefcase },
  { to: "applications", label: "Applications", icon: LayoutPanelTop },
  { to: "interview", label: "Interview prep", icon: MessageSquareQuote },
  { to: "founders", label: "Founders", icon: Users },
  { to: "contacts", label: "Hiring contacts", icon: Building2 },
];
const TOOLS = [{ to: "portfolio", label: "Portfolio", icon: AppWindow }, { to: "referrals", label: "Invite friends", icon: Gift }];
const NETWORK = { to: "network", label: "Network", icon: Network };
// Every workspace screen names itself in the tab title ("Jobs · Jingalala"), from the same labels as the sidebar so they never drift.
const SCREEN_TITLES = { ...Object.fromEntries([...CAREER, ...TOOLS, NETWORK].map((i) => [i.to, i.label])), "apply-settings": "Apply settings", apply: "Apply" };

// Just the logo: logo + wordmark + a "Dashboard" pill needs 211 px, the sidebar header has 180 px beside its toggle
// button, so the pill used to run underneath the toggle.
function Brand({ collapsed }) {
  return (
    <div className="flex items-center gap-2 min-w-0">
      <Logo variant="nav" showWordmark={!collapsed} />
    </div>
  );
}

function NavItem({ item, base, collapsed, onNavigate }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={`${base}/${item.to}`}
      onClick={onNavigate}
      onPointerEnter={() => prefetchRoute(item.to)}
      onFocus={() => prefetchRoute(item.to)}
      title={collapsed ? item.label : undefined}
      className={({ isActive }) =>
        cn("flex items-center gap-2.5 h-9 max-md:h-11 px-2.5 rounded-lg text-ui transition-colors", isActive ? "nav-active bg-white text-ink font-medium ring-1 ring-line" : "text-ink-2 hover:bg-cream-2 hover:text-ink", collapsed && "justify-center px-0")
      }
    >
      <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
      {!collapsed && item.label}
    </NavLink>
  );
}

function ProfileMenu({ collapsed, onNavigate }) {
  const { user, mode, signOut, plan, credits } = useApp();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = (e) => { if (e.type === "keydown" ? e.key === "Escape" : !ref.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const item = "flex items-center gap-2 w-full px-3 h-9 text-small text-left hover:bg-cream-2";
  return (
    <div ref={ref} className="relative p-2 border-t border-line">
      {open && (
        <div role="menu" className="absolute bottom-full left-2 right-2 mb-1 bg-white border border-line rounded-xl shadow-lg py-1 z-10 min-w-[200px]">
          <div className="px-3 py-2 text-caption text-muted border-b border-line-soft">
            {mode === "demo" ? "Demo account" : plan ? `${plan.name} plan` : "No plan"} · {fmtNumber(credits)} credits
          </div>
          {mode === "demo" ? (
            <>
              <Link role="menuitem" to="/app/resume" className={item}><ArrowLeftRight className="w-4 h-4" />Switch to my account</Link>
              <Link role="menuitem" to={SIGNUP_PATH} className={item}><CreditCard className="w-4 h-4" />Create account</Link>
            </>
          ) : (
            <>
              <Link role="menuitem" to="/plans" className={item}><CreditCard className="w-4 h-4" />Subscription</Link>
              {hasApi && env.autoApply && <Link role="menuitem" to="/app/apply" onClick={() => { setOpen(false); onNavigate?.(); }} className={item}>Apply</Link>}
              {hasApi && <Link role="menuitem" to="/app/apply-settings" onClick={() => { setOpen(false); onNavigate?.(); }} className={item}>Apply settings</Link>}
              {isAnalyticsConfigured() && (
                <button role="menuitem" type="button" onClick={() => { openAnalyticsSettings(); setOpen(false); }} className={item}>
                  Analytics settings
                </button>
              )}
              {/* Cancelling and payment methods live in the payment provider's customer portal (the Refund & Cancellation Policy points there). */}
              {plan && <a role="menuitem" href={POLICY.customerPortalUrl} target="_blank" rel="noopener noreferrer" className={item}><ExternalLink className="w-4 h-4" />Manage or cancel plan</a>}
              <Link role="menuitem" to="/demo/resume" className={item}><ArrowLeftRight className="w-4 h-4" />Open demo workspace</Link>
              <button role="menuitem" type="button" onClick={signOut} className={item}><LogOut className="w-4 h-4" />Sign out</button>
            </>
          )}
        </div>
      )}
      <button type="button" aria-label="Account menu" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}
        className={cn("w-full flex items-center gap-2.5 p-2 rounded-lg hover:bg-line-soft text-left", collapsed && "justify-center")}>
        {user?.avatar ? <img src={user.avatar} alt="" width={32} height={32} className="w-8 h-8 rounded-lg" /> : <Avatar label={initialsOf(user?.name)} square />}
        {!collapsed && (
          <>
            <span className="min-w-0 flex-1 leading-tight">
              <span className="block text-small font-medium truncate">{user?.name}</span>
              <span className="block text-caption text-muted truncate">{user?.email}</span>
            </span>
            <ChevronsUpDown className="w-4 h-4 text-muted" aria-hidden="true" />
          </>
        )}
      </button>
    </div>
  );
}

/**
 * What the account has right now, from the same state the rest of the app uses (server values in live mode). It makes no
 * claim beyond that: plan name, credits left, and where to manage it. The bar compares credits with the plan's monthly
 * allowance; a yearly purchase can hold more than one month, so the bar simply stays full.
 */
function PlanCard({ onNavigate }) {
  const { mode, plan, credits, freeStart } = useApp();
  const allowance = plan?.credits || 0;
  const pct = allowance ? Math.max(0, Math.min(100, Math.round((credits / allowance) * 100))) : 0;
  const low = allowance > 0 && credits / allowance < 0.15;
  return (
    <div className="mx-2 mb-2 rounded-xl border border-line bg-white p-3">
      <span className="block text-caption font-medium text-muted">{mode === "demo" ? "Demo workspace" : plan ? `${plan.name} plan` : freeStart ? "Welcome credits" : "No plan"}</span>
      <p className="mt-1.5 text-small text-ink"><span className="tnum font-semibold">{fmtNumber(credits)}</span> <span className="text-muted">AI credits</span></p>
      {allowance > 0 && (
        <div className={cn("meter mt-2", low && "low")} role="img" aria-label={`${credits} of ${allowance} monthly credits left`}><i style={{ width: `${pct}%` }} /></div>
      )}
      <div className="mt-2.5 flex items-center justify-between gap-2 text-caption">
        <Link to={mode === "demo" ? SIGNUP_PATH : "/plans"} onClick={onNavigate} className="font-medium text-brand-deep underline-offset-4 hover:underline max-md:py-2">{mode === "demo" ? "Create account" : freeStart ? "Choose a plan" : "Manage plan"}</Link>
        <Link to="/pricing#credits" target="_blank" rel="noopener" className="text-muted hover:text-ink underline underline-offset-4 max-md:py-2">Credit costs</Link>
      </div>
    </div>
  );
}

function SidebarBody({ collapsed, onToggle, base, onNavigate, showToggle = true }) {
  const career = base === "/app" && env.networkImportPreview ? [...CAREER, NETWORK] : CAREER;
  return (
    <div className="flex flex-col h-full">
      <div className={cn("flex items-center h-[64px] px-3 shrink-0", collapsed ? "justify-center" : "justify-between")}>
        {!collapsed && <Brand />}
        {collapsed && <Brand collapsed />}
        {showToggle && !collapsed && (
          <button type="button" onClick={onToggle} aria-label="Collapse sidebar" className="w-8 h-8 rounded-lg hover:bg-cream-2 flex items-center justify-center text-muted hover:text-ink">
            <PanelLeft className="w-4 h-4" />
          </button>
        )}
      </div>
      {showToggle && collapsed && (
        <button type="button" onClick={onToggle} aria-label="Expand sidebar" className="mx-auto mb-2 w-8 h-8 rounded-lg hover:bg-line-soft flex items-center justify-center text-muted">
          <PanelLeft className="w-4 h-4" />
        </button>
      )}
      <nav aria-label="Application" className="flex-1 overflow-y-auto px-2 pt-2">
        {!collapsed && <p className="px-2.5 pb-1.5 text-caption font-medium text-muted">Career</p>}
        <div className="flex flex-col gap-0.5">{career.map((i) => <NavItem key={i.to} item={i} base={base} collapsed={collapsed} onNavigate={onNavigate} />)}</div>
        {!collapsed && <p className="px-2.5 pt-5 pb-1.5 text-caption font-medium text-muted">Tools</p>}
        {collapsed && <div className="h-4" />}
        <div className="flex flex-col gap-0.5">{TOOLS.map((i) => <NavItem key={i.to} item={i} base={base} collapsed={collapsed} onNavigate={onNavigate} />)}</div>
      </nav>
      {!collapsed && <PlanCard onNavigate={onNavigate} />}
      <ProfileMenu collapsed={collapsed} onNavigate={onNavigate} />
    </div>
  );
}

export default function DashboardLayout() {
  const { mode, base, user, authLoaded, isSignedIn, plan, credits, needsPlan, subscriptionLoading } = useApp();
  const { pathname, search } = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);

  useEffect(() => setDrawer(false), [pathname]);
  const screen = pathname.split("/")[2];   // /app/jobs -> "jobs", /demo/interview/job_1 -> "interview"
  useEffect(() => { if (SCREEN_TITLES[screen]) document.title = `${SCREEN_TITLES[screen]} · Jingalala`; }, [screen]);
  useEffect(() => (mode === "app" ? prefetchWhenIdle() : undefined), [mode]);   // warm the busiest screens' code while idle
  useEffect(() => {
    if (!drawer) return;
    const k = (e) => e.key === "Escape" && setDrawer(false);
    document.addEventListener("keydown", k);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", k); document.body.style.overflow = ""; };
  }, [drawer]);

  // The welcome questions come first: an account that hasn't finished them is sent there (and back to where it was going
  // afterwards) BEFORE the plan check below can send it to the plans page. See lib/welcomeGate.js.
  const welcome = useWelcomeGate({ enabled: mode === "app" && isSignedIn, userId: user?.id });

  if (!authLoaded) return <div className="h-screen flex items-center justify-center"><Skeleton className="w-40 h-6" /></div>;
  // Not signed in: sign-in, then back to this page. A failed sign-in lands back here with its error in the URL: pass it on so the sign-in page can say so.
  if (mode === "app" && !isSignedIn) return <Navigate to={signInUrl({ from: pathname + search, error: returnedAuthError(search) })} replace />;
  if (mode === "app" && welcome === "checking") return <div className="h-screen flex items-center justify-center"><Skeleton className="w-40 h-6" /></div>;
  if (mode === "app" && welcome === "needed") return <Navigate to={welcomeUrl(pathname + search)} replace />;
  // No free plan: without access (an active plan, or a free start on the welcome credits) the app is closed and the
  // plans page opens instead.
  // (Someone who has just paid is waiting for the payment webhook: AppProvider holds `needsPlan` back while it polls.)
  if (mode === "app" && subscriptionLoading) return <div className="h-screen flex items-center justify-center"><Skeleton className="w-40 h-6" /></div>;
  if (mode === "app" && needsPlan) {
    // Back from checkout without a plan: say what Dodo reported (failed / still processing / waiting), not always "pending".
    return <Navigate to={`/plans?checkout=${plansReasonFor(search)}`} replace />;
  }

  return (
    <div className="app h-screen flex bg-cream text-ink font-body overflow-hidden">
      <a href="#dash-main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:bg-white focus:px-3 focus:py-2 focus:rounded-md">Skip to content</a>
      <aside className={cn("hidden md:block shrink-0 border-r border-line bg-cream", collapsed ? "w-[64px]" : "w-[232px]")}>
        <SidebarBody collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} base={base} />
      </aside>

      {drawer && (
        <div className="md:hidden fixed inset-0 z-[60] flex">
          <div className="absolute inset-0 bg-ink/40" onClick={() => setDrawer(false)} aria-hidden="true" />
          <aside role="dialog" aria-modal="true" aria-label="Navigation" className="relative w-[272px] max-w-[85vw] bg-cream shadow-xl">
            <SidebarBody base={base} showToggle={false} onNavigate={() => setDrawer(false)} />
          </aside>
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="md:hidden h-14 shrink-0 flex items-center gap-3 px-3 border-b border-line bg-white">
          <button type="button" onClick={() => setDrawer(true)} aria-label="Open navigation" className="w-11 h-11 rounded-lg hover:bg-cream-2 flex items-center justify-center"><Menu className="w-5 h-5" /></button>
          <Brand />
        </header>
        {mode === "demo" && (
          <Notice tone="warning" className="shrink-0">Demo workspace: sample data only. No real email, AI, billing or job listings are connected.</Notice>
        )}
        {mode === "app" && plan && credits <= 0 && (
          <Notice tone="info" className="shrink-0">
            You’re out of AI credits. Your plan adds more when it renews.{" "}
            <Link to="/pricing#credits" className="underline font-medium underline-offset-4">See what each action costs</Link>.
          </Notice>
        )}
        <main id="dash-main" className="flex-1 min-h-0 overflow-y-auto">
          <Suspense fallback={<div className="p-6"><Skeleton className="h-8 w-48 mb-4" /><Skeleton className="h-64 w-full" /></div>}>
            <Outlet />
          </Suspense>
        </main>
      </div>
      <ToastViewport />
      <Suspense fallback={null}><HelpAssistant /></Suspense>
    </div>
  );
}
