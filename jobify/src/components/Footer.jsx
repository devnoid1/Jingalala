import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import Logo from "./Logo.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { OperatorLine } from "./BusinessIdentity.jsx";
import { operatorName } from "../data/business.js";
import { isAnalyticsConfigured } from "../lib/analytics.js";
import { openAnalyticsSettings } from "./AnalyticsControls.jsx";
import { scrollToSection } from "../lib/scrollToSection.js";

const linkCls = "footer-link";
const legalCls = "inline-flex min-h-[44px] items-center text-white/80 hover:text-leaf transition-colors";

/**
 * Forest footer (the same deep green as the page's one dark panel): link columns, who operates the service, the legal row, and
 * the wordmark set very large along the bottom edge, fading out (decoration only, hidden from assistive tech). Every link and
 * the business-identity line from before are kept; only the surface changed.
 */
export default function Footer() {
  const { footer } = SITE_CONTENT;
  const location = useLocation();
  const navigate = useNavigate();

  const handleAnchor = (e, href) => {
    e.preventDefault();
    const id = href.replace(/^\/?#/, "");
    if (location.pathname === "/") scrollToSection(id);
    else navigate(`/#${id}`);
  };

  return (
    <footer className="site-footer on-dark pt-16 lg:pt-24">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12">
          <div className="lg:col-span-4">
            <Logo variant="footer" onDark />
            <p className="mt-5 max-w-[320px] text-body leading-relaxed text-white/80">{footer.description}</p>
          </div>
          <div className="lg:col-span-8 grid grid-cols-1 min-[440px]:grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-8">
            {footer.linkGroups.map((group) => (
              <nav key={group.title} aria-label={group.title}>
                <h2 className="font-display text-lead font-semibold text-white">{group.title.charAt(0) + group.title.slice(1).toLowerCase()}</h2>
                <ul className="mt-2">
                  {group.links.map((link) => (
                    <li key={link.label}>
                      {link.href.startsWith("/#") ? (
                        <a href={link.href} onClick={(e) => handleAnchor(e, link.href)} className={linkCls}>{link.label}</a>
                      ) : (
                        <Link to={link.href} className={linkCls}>{link.label}</Link>
                      )}
                    </li>
                  ))}
                </ul>
              </nav>
            ))}
          </div>
        </div>

        {/* Who operates the service (shown once the legal name is set in data/business.js) */}
        <OperatorLine className="mt-12 text-small text-white/80 leading-relaxed" strongClassName="text-white" />

        <div className="mt-10 pt-6 border-t border-white/20 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 sm:gap-4 text-small text-white/80">
          <p>{`© ${new Date().getFullYear()} ${operatorName() ? operatorName().replace(/ \(.*\)$/, "") : "Jingalala"}. All rights reserved.`}</p>
          <div className="flex flex-wrap gap-x-6">
            <Link to="/privacy" className={legalCls}>Privacy Policy</Link>
            {isAnalyticsConfigured() && (
              <button type="button" onClick={openAnalyticsSettings} className={legalCls}>
                Privacy settings
              </button>
            )}
            <Link to="/terms" className={legalCls}>Terms of Service</Link>
            <Link to="/refund" className={legalCls}>Refund &amp; Cancellation</Link>
            <Link to="/delivery" className={legalCls}>Delivery Policy</Link>
          </div>
        </div>
      </div>

      <div className="wrap mt-8 lg:mt-12" aria-hidden="true">
        <p className="giant-mark -mb-[0.1em] text-center">Jingalala</p>
      </div>
    </footer>
  );
}
