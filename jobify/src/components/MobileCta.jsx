import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { PLANS } from "../data/plans.js";
import { SIGNUP_PATH } from "../data/routes.js";
import { cn } from "../lib/utils.js";

const BASIC = PLANS.find((p) => p.id === "basic");
const SHOW_ON = new Set(["/", "/about", "/support"]);

/**
 * A slim call-to-action pinned to the bottom of the screen on phones, on the pages where a visitor is deciding.
 * It states the price and the renewal in the same breath as the button (no hidden terms), appears only after the visitor
 * has scrolled past the first screen, and steps aside near the footer so it never covers policy links or contact details.
 * Hidden from assistive tech and the tab order while it is off screen.
 */
export default function MobileCta() {
  const { pathname } = useLocation();
  const eligible = SHOW_ON.has(pathname);
  const [show, setShow] = useState(false);

  useEffect(() => {
    if (!eligible) return undefined;
    const update = () => {
      const y = window.scrollY;
      const nearEnd = window.innerHeight + y > document.documentElement.scrollHeight - 520;
      setShow(y > 560 && !nearEnd);
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [eligible, pathname]);

  if (!eligible) return null;
  return (
    <div
      aria-hidden={!show}
      inert={!show}
      className={cn(
        "lg:hidden fixed inset-x-3 bottom-3 z-40 flex items-center justify-between gap-3 rounded-full border border-line bg-white py-2 pl-5 pr-2 shadow-app",
        "motion-safe:transition-[transform,opacity] motion-safe:duration-300",
        show ? "translate-y-0 opacity-100" : "pointer-events-none translate-y-6 opacity-0"
      )}
    >
      <p className="font-body text-[12px] leading-snug text-ink-2">
        <span className="font-semibold text-ink">First week ${BASIC.intro.amount}</span>, then ${BASIC.monthly}/month.
        <br />Cancel any time.
      </p>
      <Link to={SIGNUP_PATH} className="inline-flex h-11 shrink-0 items-center justify-center rounded-full bg-brand px-6 font-body text-[14px] font-medium text-white hover:bg-brand-hover">
        Get Started
      </Link>
    </div>
  );
}
