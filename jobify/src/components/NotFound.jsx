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
      <p className="kicker"><b>Error 404</b></p>
      <h1 className="mt-8 font-display text-[clamp(2.6rem,1.4rem+5vw,5.4rem)] leading-[0.98] tracking-[-0.045em] text-ink max-w-[820px]">
        This page is <span className="marker">not here.</span>
      </h1>
      <p className="mt-6 max-w-[520px] font-body text-[16px] text-ink-2 leading-relaxed">
        The requested page could not be located. It may have been moved, renamed, or is temporarily unavailable.
      </p>
      <Link to="/" className="btn mt-9">
        <ArrowLeft className="w-4 h-4" aria-hidden="true" />
        <span>Return to home</span>
      </Link>
    </main>
  );
}
