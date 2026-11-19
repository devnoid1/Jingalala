import React, { Suspense, lazy, useState, useEffect, useRef } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { preloadAuth, useAuthState } from "../lib/auth.jsx";

const AccountButton = lazy(() => import("./AccountButton.jsx"));   // account menu: its own chunk
import Logo from "./PubLogo.jsx";
import { NAV_LINKS } from "../data/routes.js";
import { SITE_CONTENT } from "../data/siteContent.js";
import { cn } from "../lib/utils.js";

export default function Navbar() {
  const { isLoaded: authReady, isSignedIn: signedIn } = useAuthState();   // anonymous until auth is mounted
  const [isScrolled, setIsScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const menuButtonRef = useRef(null);

  const isHome = location.pathname === "/";

  useEffect(() => {
    const handleScroll = () => {
      setIsScrolled(window.scrollY > 12);
    };
    window.addEventListener("scroll", handleScroll, { passive: true });
    handleScroll();
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    if (mobileMenuOpen) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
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
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-[100] focus:px-4 focus:py-3 focus:bg-forest focus:text-white focus:rounded-md"
      >
        Skip to content
      </a>

      <header
        className={cn("sticky top-0 z-50 w-full bg-cream border-b transition-colors duration-200", isScrolled ? "border-line" : "border-transparent")}
      >
        <div className="wrap h-[60px] md:h-[68px] flex items-center justify-between">
          {/* Left: Logo */}
          <div className="flex items-center">
            <Logo variant="nav" />
          </div>

          {/* Center: Clean Nav Links */}
          <nav
            aria-label="Primary"
            className="hidden md:flex items-center gap-8 text-[14px]"
          >
            {NAV_LINKS.map((link) =>
              link.isAnchor ? (
                <a
                  key={link.label}
                  href={link.href}
                  onClick={(e) => handleLinkClick(e, link)}
                  className="font-body text-ink-2 transition-colors duration-150 hover:text-brand-800 py-1"
                >
                  {link.label}
                </a>
              ) : (
                <Link
                  key={link.label}
                  to={link.href}
                  aria-current={location.pathname === link.href ? "page" : undefined}
                  className={cn(
                    "font-body transition-colors duration-150 hover:text-brand-800 py-1",
                    location.pathname === link.href ? "text-ink marker" : "text-ink-2"
                  )}
                >
                  {link.label}
                </Link>
              )
            )}
          </nav>

          {/* Right: Actions */}
          <div className="hidden md:flex items-center gap-4">
            {authReady && !signedIn && (<>
              <Link
                to="/signin" onPointerEnter={preloadAuth} onFocus={preloadAuth}
                className="text-[14px] font-body text-ink-2 hover:text-brand-800 px-2 py-1 transition-colors"
              >
                {SITE_CONTENT.brand.navSignIn}
              </Link>
              <Link
                to="/signup" onPointerEnter={preloadAuth} onFocus={preloadAuth}
                className="btn !min-h-[40px] !px-5 !text-[13.5px]"
              >
                {SITE_CONTENT.brand.navCta}
              </Link>
            </>)}
            {authReady && signedIn && (<>
              <Link to="/app/resume" className="text-[14px] font-body text-muted hover:text-ink px-2 py-1">Open app</Link>
              <Suspense fallback={null}><AccountButton /></Suspense>
            </>)}
          </div>

          {/* Mobile Hamburger Button */}
          <div className="flex md:hidden items-center">
            <button
              ref={menuButtonRef}
              type="button"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-menu"
              aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
              className="w-[44px] h-[44px] flex items-center justify-center rounded-lg text-ink hover:bg-cream-2 transition-colors"
            >
              {mobileMenuOpen ? (
                <X className="w-5 h-5" />
              ) : (
                <Menu className="w-5 h-5" />
              )}
            </button>
          </div>
        </div>

        {/* Mobile Navigation Drawer */}
        {mobileMenuOpen && (
          <div
            id="mobile-menu"
            className="md:hidden fixed inset-x-0 top-[61px] bottom-0 bg-cream z-40 border-t border-line flex flex-col justify-between p-6 overflow-y-auto"
          >
            <nav className="flex flex-col divide-y divide-cream-2">
              {NAV_LINKS.map((link) =>
                link.isAnchor ? (
                  <a
                    key={link.label}
                    href={link.href}
                    onClick={(e) => handleLinkClick(e, link)}
                    className="flex items-center h-[56px] font-display text-[22px] text-ink"
                  >
                    {link.label}
                  </a>
                ) : (
                  <Link
                    key={link.label}
                    to={link.href}
                    onClick={() => setMobileMenuOpen(false)}
                    className="flex items-center h-[56px] font-display text-[22px] text-ink"
                  >
                    {link.label}
                  </Link>
                )
              )}
            </nav>

            <div className="pt-6 pb-6 border-t border-line flex flex-col gap-3">
              {authReady && !signedIn && (<>
                <Link
                  to="/signin" onPointerEnter={preloadAuth} onFocus={preloadAuth}
                  onClick={() => setMobileMenuOpen(false)}
                  className="btn btn-ghost w-full"
                >
                  {SITE_CONTENT.brand.navSignIn}
                </Link>
                <Link
                  to="/signup" onPointerEnter={preloadAuth} onFocus={preloadAuth}
                  onClick={() => setMobileMenuOpen(false)}
                  className="btn w-full"
                >
                  {SITE_CONTENT.brand.navCta}
                </Link>
              </>)}
              {authReady && signedIn && (<>
                <div className="flex items-center justify-center gap-4">
                  <Link to="/app/resume" onClick={() => setMobileMenuOpen(false)} className="text-[15px] font-medium">Open app</Link>
                  <Suspense fallback={null}><AccountButton /></Suspense>
                </div>
              </>)}
            </div>
          </div>
        )}
      </header>
    </>
  );
}
