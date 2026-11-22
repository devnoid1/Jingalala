import React, { Suspense } from "react";
import { Routes, StaticRouter } from "react-router-dom";
import { prerender } from "react-dom/static";
import { publicRoutes } from "./PublicRoutes.jsx";

/**
 * Build-time entry (vite build --ssr, see package.json "prerender"): renders a public page to an HTML string.
 * scripts/prerender.mjs saves the result into dist/ so every public URL answers with its real content, not an empty
 * <div id="root">. The browser still mounts the normal client app over it. `prerender` (react-dom/static) waits for the
 * lazily loaded sections, so the saved page contains pricing, FAQ and contact as well as the hero.
 */
export async function render(url) {
  const { prelude } = await prerender(
    <StaticRouter location={url}>
      <Suspense fallback={null}>
        <Routes>{publicRoutes}</Routes>
      </Suspense>
    </StaticRouter>
  );
  return new Response(prelude).text();
}
