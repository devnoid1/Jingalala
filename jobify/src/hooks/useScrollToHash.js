import { useEffect } from "react";
import { useLocation } from "react-router-dom";

/**
 * Automatically scrolls to the target hash element smoothly upon route change or initial load.
 */
export function useScrollToHash() {
  const location = useLocation();

  useEffect(() => {
    if (!location.hash) {
      if (location.pathname === "/") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
      return;
    }

    const targetId = location.hash.replace("#", "");
    const go = (behavior) => document.getElementById(targetId)?.scrollIntoView({ behavior });
    // Sections below the fold mount on demand (components/deferred.jsx): scroll to the placeholder now, then settle
    // once the real section has replaced it and the page height has changed.
    const timers = [setTimeout(() => go("smooth"), 100), setTimeout(() => go("auto"), 900), setTimeout(() => go("auto"), 2000)];

    return () => timers.forEach(clearTimeout);
  }, [location.pathname, location.hash]);
}
