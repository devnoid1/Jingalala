import { useEffect } from "react";
import { fullTitle, metaFor } from "../data/seo.js";

/**
 * Keeps document.title in step with the pre-rendered <title> (data/seo.js) when a visitor navigates client-side.
 * Also scrolls to the top for pages opened without a hash.
 */
export function usePageTitle(path) {
  useEffect(() => {
    const page = metaFor(path);
    if (page) document.title = fullTitle(page);
    if (!window.location.hash) window.scrollTo(0, 0);
  }, [path]);
}
