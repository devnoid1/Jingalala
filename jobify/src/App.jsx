import React, { Suspense, lazy } from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { AppProvider } from "./app/AppProvider.jsx";
import AuthGate from "./components/AuthGate.jsx";
import DashboardLayout from "./app/DashboardLayout.jsx";
import NotFound from "./components/NotFound.jsx";
import AnalyticsControls from "./components/AnalyticsControls.jsx";
import { PublicLayout, publicRoutes } from "./PublicRoutes.jsx";
import { env, hasApi } from "./config/env.js";
import "./styles/app.css";

const ResumePage = lazy(() => import("./app/pages/ResumePage.jsx"));
const ApplySettingsPage = lazy(() => import("./app/pages/ApplySettingsPage.jsx"));
const ApplyDraftPage = lazy(() => import("./app/pages/ApplyDraftPage.jsx"));
const ApplyHubPage = lazy(() => import("./app/pages/ApplyHubPage.jsx"));
const JobsPage = lazy(() => import("./app/pages/JobsPage.jsx"));
const ApplicationsPage = lazy(() => import("./app/pages/ApplicationsPage.jsx"));
const FoundersPage = lazy(() => import("./app/pages/FoundersPage.jsx"));
const ContactsPage = lazy(() => import("./app/pages/ContactsPage.jsx"));
const PortfolioPage = lazy(() => import("./app/pages/PortfolioPage.jsx"));
const ReferralsPage = lazy(() => import("./app/pages/ReferralsPage.jsx"));
const InterviewPage = lazy(() => import("./app/pages/InterviewPage.jsx"));
const NetworkPage = lazy(() => import("./app/pages/NetworkPage.jsx"));
const PortfolioPublicPage = lazy(() => import("./components/PortfolioPublicPage.jsx"));
const SignInPage = lazy(() => import("./app/pages/SignInPage.jsx"));
const PlansPage = lazy(() => import("./app/pages/PlansPage.jsx"));
const OnboardingPage = lazy(() => import("./app/pages/OnboardingPage.jsx"));
const CheckoutPage = lazy(() => import("./app/pages/CheckoutPage.jsx"));

/** Old /signup links (emails, bookmarks) land on the account screen in sign-up mode. Plans come after the account. */
function SignupRedirect() {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  params.set("mode", "signup");
  return <Navigate to={`/signin?${params}`} replace />;
}

/** The old chat screen is gone; keep its links (and ?checkout=success) working by landing on Resume. */
function ChatRedirect() {
  const { search } = useLocation();
  return <Navigate to={`../resume${search}`} replace />;
}

const workspace = (
  <>
    <Route index element={<Navigate to="resume" replace />} />
    <Route path="resume" element={<ResumePage />} />
    <Route path="resume/:jobId" element={<ResumePage />} />
    <Route path="chat" element={<ChatRedirect />} />
    <Route path="jobs" element={<JobsPage />} />
    <Route path="applications" element={<ApplicationsPage />} />
    <Route path="founders" element={<FoundersPage />} />
    <Route path="contacts" element={<ContactsPage />} />
    <Route path="portfolio" element={<PortfolioPage />} />
    <Route path="referrals" element={<ReferralsPage />} />
    <Route path="interview" element={<InterviewPage />} />
    <Route path="interview/:jobId" element={<InterviewPage />} />
  </>
);

function AppContent() {
  const { pathname } = useLocation();
  const noticeBelowWorkspace = /^\/(app|demo)\/jobs\/?$/i.test(pathname)
    || (env.networkImportPreview && /^\/app\/network\/?$/i.test(pathname));
  // Leave room below the mobile job board and Network page for the analytics notice and its controls.
  const layout = noticeBelowWorkspace
    ? "contents max-md:flex max-md:h-dvh max-md:flex-col max-md:[&>.app]:min-h-0 max-md:[&>.app]:flex-1"
    : "contents";
  return (
    <div className={layout}>
      <Suspense fallback={<div className="min-h-screen" aria-busy="true" />}>
        <Routes>
          {/* Marketing + policy pages: src/PublicRoutes.jsx (also pre-rendered to static HTML at build time) */}
          {publicRoutes}

          {/* Account flow */}
          <Route path="/signin" element={<SignInPage />} />
          <Route path="/login" element={<Navigate to="/signin" replace />} />
          <Route path="/signup" element={<SignupRedirect />} />
          <Route path="/plans" element={<PlansPage />} />
          <Route path="/checkout" element={<CheckoutPage />} />
          {/* A candidate's published portfolio: public, no app chrome, no analytics (AnalyticsControls skips /p/) */}
          <Route path="/p/:username" element={<PortfolioPublicPage />} />

          {/* Welcome flow: its own full-screen layout (signs in first when needed) */}
          <Route path="/app/welcome" element={<OnboardingPage />} />
          <Route path="/demo/welcome" element={<OnboardingPage />} />

          {/* Product workspaces: /demo is open sample data, /app requires a signed-in session */}
          <Route path="/demo" element={<DashboardLayout />}>{workspace}</Route>
          <Route path="/app" element={<DashboardLayout />}>
            {workspace}
            {hasApi && <Route path="apply-settings" element={<ApplySettingsPage />} />}
            {hasApi && env.autoApply && <Route path="apply" element={<ApplyHubPage />} />}
            {hasApi && env.autoApply && <Route path="apply/:draftId" element={<ApplyDraftPage />} />}
            {env.networkImportPreview && <Route path="network" element={<NetworkPage />} />}
          </Route>

          <Route element={<PublicLayout />}><Route path="*" element={<NotFound />} /></Route>
        </Routes>
      </Suspense>
      <AnalyticsControls inlineNoticeOnMobile={noticeBelowWorkspace} />
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthGate>
        <AppProvider>
          <AppContent />
        </AppProvider>
      </AuthGate>
    </BrowserRouter>
  );
}
