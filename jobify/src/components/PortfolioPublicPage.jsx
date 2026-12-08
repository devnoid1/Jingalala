import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { portfolioService } from "../services/portfolioService.js";
import { USERNAME_RE, pageDescription, pageTitle } from "../lib/portfolioView.js";
import PortfolioView from "./PortfolioView.jsx";
import "../styles/portfolio.css";

/**
 * /p/:username: a candidate's published portfolio, for anyone with the link (no sign-in, no app chrome).
 *
 * It shows only the snapshot the owner published (GET /api/portfolio/:username); edits made afterwards stay private until
 * they publish again. This page sends no analytics (AnalyticsControls skips /p/): a recruiter reading a candidate's page is
 * not our visitor to measure.
 */

function setMeta(name, content) {
  let el = document.head.querySelector(`meta[name="${name}"]`);
  const created = !el;
  if (!el) { el = document.createElement("meta"); el.setAttribute("name", name); document.head.appendChild(el); }
  const before = el.getAttribute("content");
  el.setAttribute("content", content);
  return () => { if (created) el.remove(); else if (before !== null) el.setAttribute("content", before); };
}

function State({ title, children, action }) {
  return (
    <div className="pf pf-state" role="status">
      <div>
        <h1>{title}</h1>
        <p>{children}</p>
        {action}
      </div>
    </div>
  );
}

export default function PortfolioPublicPage() {
  const { username = "" } = useParams();
  const name = username.toLowerCase();
  const [state, setState] = useState({ status: "loading", data: null });

  const load = useCallback(async () => {
    if (!USERNAME_RE.test(name)) return setState({ status: "missing", data: null });
    setState({ status: "loading", data: null });
    try {
      const data = await portfolioService.getPublic(name);
      setState(data ? { status: "ok", data } : { status: "missing", data: null });
    } catch {
      setState({ status: "error", data: null });
    }
  }, [name]);

  useEffect(() => { load(); }, [load]);

  // A missing, unpublished or failed page should never be indexed under this address.
  useEffect(() => (state.status === "missing" || state.status === "error" ? setMeta("robots", "noindex") : undefined), [state.status]);

  useEffect(() => {
    if (state.status !== "ok") return undefined;
    const before = document.title;
    document.title = pageTitle(state.data);
    const undo = setMeta("description", pageDescription(state.data) || `${pageTitle(state.data)}'s portfolio`);
    return () => { document.title = before; undo(); };
  }, [state]);

  if (state.status === "loading") {
    return (
      <div className="pf pf-state" aria-busy="true" aria-label="Loading portfolio">
        <div className="pf-skeleton" aria-hidden="true"><i /><i /><i /><i /></div>
      </div>
    );
  }
  if (state.status === "missing") {
    return (
      <State title="No portfolio here" action={<Link className="pf-btn pf-btn-primary" to="/">Go to Jingalala</Link>}>
        This address doesn’t match a published portfolio. It may have been unpublished, or the link may have a typo.
      </State>
    );
  }
  if (state.status === "error") {
    return (
      <State title="Couldn’t load this portfolio" action={<button type="button" className="pf-btn pf-btn-primary" onClick={load}>Try again</button>}>
        Something went wrong on our side. Check your connection and try again.
      </State>
    );
  }
  return <PortfolioView data={state.data} />;
}
