import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import PubLogo from "./PubLogo.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { OperatorLine } from "./BusinessIdentity.jsx";
import { operatorName } from "../data/business.js";
import { isAnalyticsConfigured } from "../lib/analytics.js";
import { openAnalyticsSettings } from "./AnalyticsControls.jsx";

const linkCls = "inline-flex min-h-[44px] items-center font-body text-[14px] text-white/75 hover:text-[#FFE14D] transition-colors";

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
    <footer className="band-dark on-dark pt-16 pb-8 border-t border-white/10">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12">
          <div className="lg:col-span-4">
            <PubLogo variant="footer" onDark />
            <p className="mt-5 max-w-[320px] font-body text-[14px] leading-relaxed text-white/65">{footer.description}</p>
          </div>
          <div className="lg:col-span-8 grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-10">
            {footer.linkGroups.map((group) => (
              <nav key={group.title} aria-label={group.title}>
                <h2 className="font-mono text-[12px] font-medium uppercase tracking-[0.06em] text-white/55">{group.title}</h2>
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
        <OperatorLine className="mt-12 text-[12.5px] font-body text-white/60 leading-relaxed" />

        <div className="mt-10 pt-6 border-t border-white/15 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-[13px] font-body text-white/60">
          <p>{`© ${new Date().getFullYear()} ${operatorName() ? operatorName().replace(/ \(.*\)$/, "") : "Jingalala"}. All rights reserved.`}</p>
          <div className="flex flex-wrap gap-x-6">
            <Link to="/privacy" className="inline-flex min-h-[44px] items-center hover:text-white transition-colors">Privacy Policy</Link>
            {isAnalyticsConfigured() && (
              <button type="button" onClick={openAnalyticsSettings} className="inline-flex min-h-[44px] items-center hover:text-white transition-colors">
                Privacy settings
              </button>
            )}
            <Link to="/terms" className="inline-flex min-h-[44px] items-center hover:text-white transition-colors">Terms of Service</Link>
            <Link to="/refund" className="inline-flex min-h-[44px] items-center hover:text-white transition-colors">Refund &amp; Cancellation</Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
