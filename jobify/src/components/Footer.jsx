import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import Logo from "./Logo.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { OperatorLine } from "./BusinessIdentity.jsx";
import { operatorName } from "../data/business.js";

export default function Footer() {
  const { footer } = SITE_CONTENT;
  const location = useLocation();
  const navigate = useNavigate();

  const handleLinkClick = (e, href) => {
    if (href.startsWith("#")) {
      e.preventDefault();
      const targetId = href.replace("#", "");
      if (location.pathname === "/") {
        const el = document.getElementById(targetId);
        if (el) {
          el.scrollIntoView({ behavior: "smooth" });
        }
      } else {
        navigate(`/${href}`);
      }
    }
  };

  return (
    <footer className="relative w-full overflow-hidden bg-forest px-3 sm:px-6 pt-14 md:pt-20 pb-6 sm:pb-10">
      <div className="absolute top-0 right-0 w-40 h-32 sm:w-64 sm:h-48 shape-tri-sky pointer-events-none" style={{ clipPath: "polygon(0 0, 100% 0, 100% 100%)" }} aria-hidden="true" />
      <div className="absolute top-0 right-24 sm:right-44 w-20 h-24 sm:w-32 sm:h-40 shape-tri-sun pointer-events-none" style={{ clipPath: "polygon(0 0, 100% 0, 40% 100%)" }} aria-hidden="true" />
      <div className="relative mx-auto w-full max-w-[1120px] rounded-[24px] bg-cream px-6 py-10 md:px-10 md:py-14">
        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,2fr)] gap-12 lg:gap-16 items-start">
          {/* Left Column: Brand & Mission */}
          <div className="flex flex-col items-start text-left max-w-[320px]">
            <Logo variant="footer" />
            <p className="mt-4 font-body text-[14px] text-muted leading-relaxed">
              {footer.description}
            </p>
          </div>

          {/* Right Column: 4 Link Columns */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-8 text-left font-body">
            {footer.linkGroups.map((group) => (
              <div key={group.title} className="flex flex-col gap-3">
                <span className="text-[11.5px] font-semibold text-brand-deep tracking-wider uppercase">
                  {group.title}
                </span>
                <ul className="space-y-2.5">
                  {group.links.map((link) => (
                    <li key={link.label}>
                      {link.href.startsWith("#") ? (
                        <a
                          href={link.href}
                          onClick={(e) => handleLinkClick(e, link.href)}
                          className="text-[13.5px] text-muted hover:text-ink transition-colors"
                        >
                          {link.label}
                        </a>
                      ) : (
                        <Link
                          to={link.href}
                          className="text-[13.5px] text-muted hover:text-ink transition-colors"
                        >
                          {link.label}
                        </Link>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        {/* Who operates the service (shown once the legal name is set in data/business.js) */}
        <OperatorLine className="mt-12 text-[12.5px] font-body text-muted leading-relaxed" />

        {/* Bottom Row */}
        <div className="mt-8 pt-8 border-t border-line-soft flex flex-col sm:flex-row items-center justify-between gap-4 text-center sm:text-left text-[13px] font-body text-muted">
          <p>{`© ${new Date().getFullYear()} ${operatorName() ? operatorName().replace(/ \(.*\)$/, "") : "Jingalala"}. All rights reserved.`}</p>
          <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2">
            <Link to="/privacy" className="hover:text-ink transition-colors">
              Privacy Policy
            </Link>
            <Link to="/terms" className="hover:text-ink transition-colors">
              Terms of Service
            </Link>
            <Link to="/refund" className="hover:text-ink transition-colors">
              Refund &amp; Cancellation
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
