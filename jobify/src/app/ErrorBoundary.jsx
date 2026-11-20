import { Component } from "react";
import { isStaleChunkError, reloadOnceForStaleChunk } from "../lib/staleChunk.js";

/** Catches render errors so one broken page does not blank the whole app. */
export default class ErrorBoundary extends Component {
  state = { failed: false, reloading: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error, info) {
    // A screen's code was renamed by a new deploy (lib/staleChunk.js): reload once to get the new app instead of
    // showing the error. If that was already tried in the last minute, the error screen below shows as before.
    if (isStaleChunkError(error) && reloadOnceForStaleChunk()) { this.setState({ reloading: true }); return; }
    // Hook for Sentry: Sentry.captureException(error, { extra: info })
    if (!import.meta.env.PROD) console.error(error, info);
  }
  render() {
    if (this.state.reloading) return null;
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="min-h-screen flex flex-col items-center justify-center gap-3 bg-cream p-6 text-center font-body text-ink">
        <h1 className="font-display text-[28px]">This page hit an error</h1>
        <p className="max-w-[26rem] text-[15px] leading-relaxed text-ink-2">Anything you already saved is safe. Reload to try again. If it keeps happening, tell us on the <a href="/support" className="underline underline-offset-4">support page</a>.</p>
        <button className="mt-2 inline-flex min-h-11 items-center rounded-full bg-brand px-6 text-[14px] font-medium text-paper hover:bg-brand-hover" onClick={() => location.reload()}>Reload the page</button>
      </div>
    );
  }
}
