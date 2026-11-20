import React, { Suspense, lazy, useState, useEffect, useRef } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { preloadAuth, useAuthState } from "../lib/auth.jsx";

const AccountButton = lazy(() => import("./AccountButton.jsx"));   // account menu: its own chunk
import Logo from "./PubLogo.jsx";
import { NAV_LINKS, SIGNUP_PATH } from "../data/routes.js";
import { SITE_CONTENT } from "../data/siteContent.js";

/**
 * Floating pill navigation (the whole bar is one rounded white capsule 12 px from the top edge), the only chrome on the
 * public pages. Desktop: logo, five links, sign-in and one green call to action. Phones: logo and a 44 px menu button; the
 * menu is a sheet that overlays the page (it never pushes content down). Behaviour is unchanged: anchor links scroll on
 * the home page and navigate from other pages, Escape closes the sheet and returns focus to its button, body scroll is
 * locked while it is open, and the account actions wait for auth to mount (anonymous until then).
 */
export default function Navbar() {
  const { isLoaded: authReady, isSignedIn: signedIn } = useAuthState();   // anonymous until auth is mounted
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const menuButtonRef = useRef(null);

  const isHome = location.pathname === "/";

  useEffect(() => {
    document.body.style.overflow = mobileMenuOpen ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [mobileMenuOpen]);

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === "Escape" && mobileMenuOpen) {
        setMobileMenuOpen(false);
        menuButtonRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileMenuOpen]);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname, location.hash]);

  const handleLinkClick = (e, link) => {
    if (link.isAnchor) {
      if (isHome) {
        e.preventDefault();
        const el = document.getElementById(link.targetId);
        if (el) {
          el.scrollIntoView({ behavior: "smooth" });
        }
      } else {
        navigate(link.href);
      }
    }
    setMobileMenuOpen(false);
  };

  return (
    <>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-[100] focus:px-5 focus:py-3 focus:bg-forest focus:text-white focus:rounded-full"
      >
        Skip to content
      </a>

      <header className="nav-shell">
        <div className="nav-pill">
          <Logo variant="nav" />

          <nav aria-label="Primary" className="hidden lg:flex items-center gap-1">
            {NAV_LINKS.map((link) =>
              link.isAnchor ? (
                <a key={link.label} href={link.href} onClick={(e) => handleLinkClick(e, link)} className="nav-link">
                  {link.label}
                </a>
              ) : (
                <Link
                  key={link.label}
                  to={link.href}
                  aria-current={location.pathname === link.href ? "page" : undefined}
                  className="nav-link"
                >
                  {link.label}
                </Link>
              )
            )}
          </nav>

          <div className="hidden lg:flex items-center gap-1.5">
            {authReady && !signedIn && (<>
              <Link to="/signin" onPointerEnter={preloadAuth} onFocus={preloadAuth} className="nav-link">
                {SITE_CONTENT.brand.navSignIn}
              </Link>
              <Link to={SIGNUP_PATH} onPointerEnter={preloadAuth} onFocus={preloadAuth} className="btn !min-h-[44px] !px-6 !text-[14px]">
                {SITE_CONTENT.brand.navCta}
              </Link>
            </>)}
            {authReady && signedIn && (<>
              <Link to="/app/resume" className="nav-link">Open app</Link>
              <Suspense fallback={null}><AccountButton /></Suspense>
            </>)}
          </div>

          <button
            ref={menuButtonRef}
            type="button"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-menu"
            aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
            className="lg:hidden w-11 h-11 flex items-center justify-center rounded-full text-ink hover:bg-cream-2 transition-colors"
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>

        {mobileMenuOpen && (
          <div id="mobile-menu" className="lg:hidden nav-sheet">
            <nav aria-label="Mobile" className="flex flex-col">
              {NAV_LINKS.map((link) =>
                link.isAnchor ? (
                  <a key={link.label} href={link.href} onClick={(e) => handleLinkClick(e, link)} className="flex items-center min-h-[56px] font-display text-[24px] text-ink border-b border-line-soft">
                    {link.label}
                  </a>
                ) : (
                  <Link key={link.label} to={link.href} onClick={() => setMobileMenuOpen(false)} className="flex items-center min-h-[56px] font-display text-[24px] text-ink border-b border-line-soft">
                    {link.label}
                  </Link>
                )
              )}
            </nav>

            <div className="pt-5 flex flex-col gap-3">
              {authReady && !signedIn && (<>
                <Link to={SIGNUP_PATH} onPointerEnter={preloadAuth} onFocus={preloadAuth} onClick={() => setMobileMenuOpen(false)} className="btn w-full">
                  {SITE_CONTENT.brand.navCta}
                </Link>
                <Link to="/signin" onPointerEnter={preloadAuth} onFocus={preloadAuth} onClick={() => setMobileMenuOpen(false)} className="btn btn-ghost w-full">
                  {SITE_CONTENT.brand.navSignIn}
                </Link>
              </>)}
              {authReady && signedIn && (
                <div className="flex items-center justify-center gap-4">
                  <Link to="/app/resume" onClick={() => setMobileMenuOpen(false)} className="btn w-full">Open app</Link>
                  <Suspense fallback={null}><AccountButton /></Suspense>
                </div>
              )}
            </div>
          </div>
        )}
      </header>
    </>
  );
}
