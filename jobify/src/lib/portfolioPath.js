/**
 * Is this path a candidate's public portfolio (/p/<username>)? Kept in a file of its own, with no imports, because the analytics
 * client and the API client (both in the main entry chunk) need to ask it on every page: importing it from portfolioView.js would
 * pull that whole module into the entry chunk, and the entry chunk has a size budget (CLAUDE.md, Performance).
 */
export const isPortfolioPath = (pathname) => /^\/p\/[^/]/.test(String(pathname || ""));
