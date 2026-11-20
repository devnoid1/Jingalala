import React, { useEffect } from "react";
import { Route, Outlet } from "react-router-dom";
import Navbar from "./components/Navbar.jsx";
import Hero from "./components/Hero.jsx";
import { deferred } from "./components/deferred.jsx";
import Footer from "./components/Footer.jsx";
import NotFound from "./components/NotFound.jsx";
import MobileCta from "./components/MobileCta.jsx";
import { useScrollToHash } from "./hooks/useScrollToHash.js";
import { fullTitle, metaFor } from "./data/seo.js";
import "./styles/public.css";

/**
 * The public marketing + policy pages. This one module is used by the browser app (App.jsx) AND by the static
 * pre-render (prerender.jsx -> scripts/prerender.mjs), so what a crawler reads in the saved HTML is exactly what a
 * visitor sees. Add a public page here, in data/seo.js (title, description, sitemap) and in the footer.
 */

/**
 * A page whose code loads on demand, but that can be loaded BEFORE React mounts (`preload`). main.tsx does that for the
 * page the visitor landed on, so the first client render finds the code ready and produces the same markup as the
 * pre-rendered HTML: no blank Suspense fallback replaces the static page while its chunk downloads. Navigating to
 * another page later suspends normally (React Router keeps the current page on screen until the next one is ready).
 */
function lazyPage(importer, pick = (m) => m.default) {
  let Loaded;
  let promise;
  const preload = () => (promise ||= importer().then((m) => { Loaded = pick(m); }));
  const Page = (props) => {
    if (!Loaded) throw preload();
    return <Loaded {...props} />;
  };
  Page.preload = preload;
  return Page;
}

const legal = () => import("./components/LegalPage.jsx");
const AboutPage = lazyPage(() => import("./components/AboutPage.jsx"));
const PricingPage = lazyPage(() => import("./components/PricingPage.jsx"));
const ContactPage = lazyPage(() => import("./components/ContactPage.jsx"));
const SupportPage = lazyPage(() => import("./components/SupportPage.jsx"));
const TermsPage = lazyPage(legal, (m) => m.TermsPage);
const PrivacyPage = lazyPage(legal, (m) => m.PrivacyPage);
const RefundPage = lazyPage(legal, (m) => m.RefundPage);
const DeliveryPage = lazyPage(legal, (m) => m.DeliveryPage);

const PAGE_BY_PATH = {
  "/about": AboutPage, "/pricing": PricingPage, "/contact": ContactPage, "/support": SupportPage,
  "/terms": TermsPage, "/privacy": PrivacyPage, "/refund": RefundPage, "/delivery": DeliveryPage,
};

/** Start loading the code of the public page at `pathname` (resolves immediately for any other path). */
export const preloadPublicPage = (pathname) =>
  PAGE_BY_PATH[pathname.replace(/\/+$/, "") || "/"]?.preload() ?? Promise.resolve();

// Below the fold: placeholders of their real height until near the viewport (components/deferred.jsx).
const HowItWorks = deferred(() => import("./components/HowItWorks.jsx"), { id: "how-it-works", minHeight: 1750, order: 1 });
const EverythingYouNeed = deferred(() => import("./components/EverythingYouNeed.jsx"), { id: "features", minHeight: 1200, order: 2 });
const Controls = deferred(() => import("./components/Controls.jsx"), { id: "control", minHeight: 930, order: 3 });
const FAQ = deferred(() => import("./components/FAQ.jsx"), { id: "faq", minHeight: 1440, order: 4 });
const Contact = deferred(() => import("./components/Contact.jsx"), { id: "contact", minHeight: 850, order: 5 });
const FinalCTA = deferred(() => import("./components/FinalCTA.jsx"), { minHeight: 660, order: 6 });

/**
 * Main Jingalala Landing Page
 * 01. Header & Navigation (rendered by layout wrapper)
 * 02. Hero / Product Demonstration
 * 03. How Jingalala Works
 * 04. What is inside
 * 05. You stay in control
 * 06. Frequently Asked Questions
 * 07. Get in Touch / Contact Form
 * 08. Final Conversion CTA
 * 09. Footer (rendered by layout wrapper)
 *
 * Pricing is deliberately NOT a section here: the nav's "Pricing" link opens the dedicated /pricing page, and "Get Started"
 * opens sign-up first (plans are chosen after the account exists; see SIGNUP_PATH in data/routes.js).
 */
function HomePage() {
  useEffect(() => {
    document.title = fullTitle(metaFor("/"));
  }, []);

  return (
    <main id="main-content">
      <Hero />
      <HowItWorks />
      <EverythingYouNeed />
      <Controls />
      <FAQ />
      <Contact />
      <FinalCTA />
    </main>
  );
}

/** Layout with persistent Navbar and Footer */
export function PublicLayout() {
  useScrollToHash();
  return (
    <div className="pub min-h-screen flex flex-col bg-cream text-ink">
      <Navbar />
      <div className="flex-1"><Outlet /></div>
      <Footer />
      <MobileCta />
    </div>
  );
}

export const publicRoutes = (
  <Route element={<PublicLayout />}>
    <Route path="/" element={<HomePage />} />
    <Route path="/about" element={<AboutPage />} />
    <Route path="/pricing" element={<PricingPage />} />
    <Route path="/contact" element={<ContactPage />} />
    <Route path="/support" element={<SupportPage />} />
    <Route path="/terms" element={<TermsPage />} />
    <Route path="/privacy" element={<PrivacyPage />} />
    <Route path="/refund" element={<RefundPage />} />
    <Route path="/delivery" element={<DeliveryPage />} />
    <Route path="/404" element={<NotFound />} />
  </Route>
);
