import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import Logo from "./Logo.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { OperatorLine } from "./BusinessIdentity.jsx";
import { operatorName } from "../data/business.js";
import { isAnalyticsConfigured } from "../lib/analytics.js";
import { openAnalyticsSettings } from "./AnalyticsControls.jsx";

const linkCls = "inline-flex min-h-[44px] min-w-[44px] items-center text-ui text-ink-2 hover:text-brand transition-colors";
const legalCls = "inline-flex min-h-[44px] items-center hover:text-ink transition-colors";

/**
 * Light footer: link columns, who operates the service, the legal row, and the wordmark set very large along the bottom
 * edge (decoration only, hidden from assistive tech).
 */
export default function Footer() {
  const { footer } = SITE_CONTENT;
  const location = useLocation();
  const navigate = useNavigate();

  const handleAnchor = (e, href) => {
    e.preventDefault();
    const id = href.replace(/^\/?#/, "");
    if (location.pathname === "/") document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
    else navigate(`/#${id}`);
  };

  return (
    <footer className="border-t border-line bg-cream pt-16 lg:pt-20 overflow-hidden">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12">
          <div className="lg:col-span-4">
            <Logo variant="footer" />
            <p className="mt-5 max-w-[320px] text-body leading-relaxed text-muted">{footer.description}</p>
          </div>
          <div className="lg:col-span-8 grid grid-cols-1 min-[440px]:grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-8">
            {footer.linkGroups.map((group) => (
              <nav key={group.title} aria-label={group.title}>
                <h2 className="font-display text-lead font-semibold text-ink">{group.title.charAt(0) + group.title.slice(1).toLowerCase()}</h2>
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
        <OperatorLine className="mt-12 text-small text-muted leading-relaxed" />

        <div className="mt-10 pt-6 border-t border-line flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 sm:gap-4 text-small text-muted">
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
