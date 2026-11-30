import React, { useEffect, useRef, useState } from "react";
import { ExternalLink, ListTodo } from "lucide-react";
import { Link } from "react-router-dom";
import { applyService } from "../../services/applyService.js";
import { useApp } from "../AppProvider.jsx";
import { Button, EmptyState, PageHeader, Skeleton } from "../ui.jsx";

const instructions = {
  manual_form: "Complete these fields on the employer’s site.",
  review_form: "Review the latest employer form before confirming again.",
  check_receipt: "Check with the employer before applying again.",
};
const linkStyle = "inline-flex items-center gap-1.5 text-small font-medium text-brand-deep underline underline-offset-4";

export default function NeedsYouPage() {
  const { user } = useApp();
  return <NeedsYouQueue key={user?.id} />;
}

function NeedsYouQueue() {
  const [page, setPage] = useState(1);
  const [queue, setQueue] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const action = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    applyService.tasks(page, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      if (!data.items.length && page > 1) setPage(page - 1);
      else setQueue(data);
    }).catch((err) => {
      if (!controller.signal.aborted) setError(err.message || "Couldn’t load your queue.");
    });
    return () => {
      controller.abort();
      action.current?.abort();
      action.current = null;
    };
  }, [page, refresh]);

  async function finish(item) {
    if (action.current) return;
    const controller = new AbortController();
    action.current = controller;
    setBusy(item.id);
    setError("");
    try {
      await applyService.completeTask(item.id, item.basis, controller.signal);
      if (!controller.signal.aborted) {
        setQueue((current) => ({
          ...current, items: current.items.filter((task) => task.id !== item.id), total: current.total - 1,
        }));
        setRefresh((n) => n + 1);
      }
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message || "Couldn’t update this item.");
    } finally {
      if (action.current === controller) action.current = null;
      if (!controller.signal.aborted) setBusy(null);
    }
  }

  const browse = (next) => {
    setQueue(null);
    setError("");
    setPage(next);
  };

  return (
    <div className="min-h-full">
      <PageHeader icon={ListTodo} title="Needs you" />
      <div className="mx-auto flex max-w-3xl flex-col gap-4 p-4 md:p-6">
        {error && (
          <div role="alert" className="rounded-xl border border-line bg-white p-4 text-small">
            <p className="text-danger-deep">{error}</p>
            <Button variant="outline" size="sm" className="mt-2" onClick={() => { setError(""); setRefresh((n) => n + 1); }}>Reload queue</Button>
          </div>
        )}
        {!error && !queue && <Skeleton className="h-32 w-full" />}
        {queue && queue.total === 0 && <EmptyState icon={ListTodo} title="You’re caught up" text="Applications that need your attention will appear here." />}
        {queue?.items.map((item) => (
          <article key={item.id} className="rounded-xl border border-line bg-white p-5">
            <h2 className="text-body-lg font-semibold">{item.title}</h2>
            <p className="text-small text-muted">{item.company}</p>
            <p className="mt-3 text-small font-medium">{instructions[item.kind]}</p>
            {item.details.length > 0 && <ul className="mt-2 list-disc space-y-1 pl-5 text-small text-muted">
              {item.details.map((detail, index) => <li key={index}>{detail}</li>)}
            </ul>}
            <div className="mt-4 flex flex-wrap items-center gap-3">
              {item.kind === "review_form" ? (
                <Link className={linkStyle} to={`/app/apply-review/${item.jobId}`}>Review application</Link>
              ) : (
                <a className={linkStyle} href={item.postingUrl} target="_blank" rel="noopener noreferrer">
                  Open employer site <ExternalLink size={14} aria-hidden="true" />
                </a>
              )}
              <Button variant="outline" size="sm" disabled={busy != null} onClick={() => finish(item)}>Mark as done</Button>
            </div>
          </article>
        ))}
        {queue && (queue.page > 1 || queue.total > queue.pageSize) && (
          <nav aria-label="Needs-you pages" className="flex items-center justify-between">
            <Button variant="outline" disabled={busy != null || queue.page <= 1} onClick={() => browse(page - 1)}>Previous</Button>
            <Button variant="outline" disabled={busy != null || queue.page * queue.pageSize >= queue.total} onClick={() => browse(page + 1)}>Next</Button>
          </nav>
        )}
      </div>
    </div>
  );
}
