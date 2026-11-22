import React, { useEffect } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";

export default function NotFound() {
  useEffect(() => {
    document.title = "404 Page Not Found | Jingalala";
    window.scrollTo(0, 0);
  }, []);

  return (
    <main id="main-content" className="wrap min-h-[60vh] py-20 md:py-28">
      <h1 className="font-display text-[clamp(2.6rem,1.4rem+5vw,5.4rem)] leading-[0.98] tracking-[-0.045em] text-ink max-w-[820px]">
        This page is <span className="marker">not here.</span>
      </h1>
      <p className="mt-6 max-w-[520px] font-body text-body-lg text-ink-2 leading-relaxed">
        Check the address for typos, or head back to a page that exists.
        The requested page could not be located. It may have been moved, renamed, or is temporarily unavailable.
      </p>
      <div className="mt-9 flex flex-col sm:flex-row gap-3">
        <Link to="/" className="btn">
          <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          <span>Return to home</span>
        </Link>
        <Link to="/support" className="btn btn-ghost">Get help</Link>
      </div>
    </main>
  );
}
