import React, { Suspense, lazy, useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate, Outlet, useLocation } from "react-router-dom";
import { AppProvider } from "./app/AppProvider.jsx";
import ClerkGate from "./components/ClerkGate.jsx";
import DashboardLayout from "./app/DashboardLayout.jsx";
import Navbar from "./components/Navbar.jsx";
import Hero from "./components/Hero.jsx";
import { deferred } from "./components/deferred.jsx";
import Footer from "./components/Footer.jsx";
import StubPage from "./components/StubPage.jsx";
import { PrivacyPage, TermsPage } from "./components/LegalPage.jsx";
import NotFound from "./components/NotFound.jsx";
import { STUB_ROUTES } from "./data/routes.js";
import { useScrollToHash } from "./hooks/useScrollToHash.js";

// Below the fold: placeholders of their real height until near the viewport (components/deferred.jsx).
const JobCategories = deferred(() => import("./components/JobCategories.jsx"), { id: "categories", minHeight: 598, order: 0 });
const HowItWorks = deferred(() => import("./components/HowItWorks.jsx"), { id: "how-it-works", minHeight: 1072, order: 1 });
const EverythingYouNeed = deferred(() => import("./components/EverythingYouNeed.jsx"), { minHeight: 1187, order: 2 });
const Pricing = deferred(() => import("./components/Pricing.jsx"), { id: "pricing", minHeight: 1108, order: 3 });
const Testimonials = deferred(() => import("./components/Testimonials.jsx"), { minHeight: 753, order: 4 });
const FAQ = deferred(() => import("./components/FAQ.jsx"), { id: "faq", minHeight: 894, order: 5 });
const Contact = deferred(() => import("./components/Contact.jsx"), { id: "contact", minHeight: 722, order: 6 });
const FinalCTA = deferred(() => import("./components/FinalCTA.jsx"), { minHeight: 646, order: 7 });

const ResumePage = lazy(() => import("./app/pages/ResumePage.jsx"));
const JobsPage = lazy(() => import("./app/pages/JobsPage.jsx"));
const ApplicationsPage = lazy(() => import("./app/pages/ApplicationsPage.jsx"));
const FoundersPage = lazy(() => import("./app/pages/FoundersPage.jsx"));
const PortfolioPage = lazy(() => import("./app/pages/PortfolioPage.jsx"));
const SignInPage = lazy(() => import("./app/pages/SignInPage.jsx"));
const PlansPage = lazy(() => import("./app/pages/PlansPage.jsx"));
const OnboardingPage = lazy(() => import("./app/pages/OnboardingPage.jsx"));
const CheckoutPage = lazy(() => import("./app/pages/CheckoutPage.jsx"));

function SignupRedirect() {
  const { search } = useLocation();
  return <Navigate to={`/plans${search}`} replace />;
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
    <Route path="portfolio" element={<PortfolioPage />} />
  </>
);

/**
 * Main Jingalala Landing Page
 * Faithfully following the 11-section information architecture of Aarivi:
 * 01. Header & Navigation (rendered by layout wrapper)
 * 02. Hero / Product Demonstration
 * 03. Explore Job Categories
 * 04. How Jingalala Works
 * 05. Everything You Need
 * 06. Pricing Plans
 * 07. Customer Testimonials
 * 08. Frequently Asked Questions
 * 09. Get in Touch / Contact Form
 * 10. Final Conversion CTA
 * 11. Footer (rendered by layout wrapper)
 */
function HomePage() {
  useEffect(() => {
    document.title = "Jingalala - Job Search & Application Management";
  }, []);

  return (
    <main id="main-content">
      {/* 02. Hero / Product Demonstration */}
      <Hero />

      {/* 03. Explore Job Categories */}
      <JobCategories />

      {/* 04. How Jingalala Works */}
      <HowItWorks />

      {/* 05. Everything You Need */}
      <EverythingYouNeed />

      {/* 06. Pricing Plans */}
      <Pricing />

      {/* 07. Customer Testimonials */}
      <Testimonials />

      {/* 08. Frequently Asked Questions */}
      <FAQ />

      {/* 09. Get in Touch / Contact Form */}
      <Contact />

      {/* 10. Final Conversion CTA */}
      <FinalCTA />
    </main>
  );
}

/**
 * Layout orchestrator with persistent Navbar, Router, and Footer
 */
function PublicLayout() {
  useScrollToHash();
  return (
    <div className="min-h-screen flex flex-col bg-white text-[#161616]">
      {/* 01. Header & Navigation */}
      <Navbar />
      <div className="flex-1"><Outlet /></div>
      {/* 11. Footer */}
      <Footer />
    </div>
  );
}

function AppContent() {
  return (
    <Suspense fallback={<div className="min-h-screen" aria-busy="true" />}>
      <Routes>
        <Route element={<PublicLayout />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/404" element={<NotFound />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/terms" element={<TermsPage />} />
          {STUB_ROUTES.map((route) => (
            <Route key={route.path} path={route.path} element={<StubPage title={route.title} description={route.description} />} />
          ))}
        </Route>

        {/* Account flow */}
        <Route path="/signin" element={<SignInPage />} />
        <Route path="/login" element={<Navigate to="/signin" replace />} />
        <Route path="/signup" element={<SignupRedirect />} />
        <Route path="/plans" element={<PlansPage />} />
        <Route path="/checkout" element={<CheckoutPage />} />

        {/* Welcome flow: its own full-screen layout (signs in first when needed) */}
        <Route path="/app/welcome" element={<OnboardingPage />} />
        <Route path="/demo/welcome" element={<OnboardingPage />} />

        {/* Product workspaces: /demo is open sample data, /app requires a Clerk session */}
        <Route path="/demo" element={<DashboardLayout />}>{workspace}</Route>
        <Route path="/app" element={<DashboardLayout />}>{workspace}</Route>

        <Route element={<PublicLayout />}><Route path="*" element={<NotFound />} /></Route>
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ClerkGate>
        <AppProvider>
          <AppContent />
        </AppProvider>
      </ClerkGate>
    </BrowserRouter>
  );
}
