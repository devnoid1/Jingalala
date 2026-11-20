import React, { useEffect, useState } from "react";
import { Check, Copy, Gift } from "lucide-react";
import { useApp } from "../AppProvider.jsx";
import { referralService } from "../../services/referralService.js";
import { Button, PageHeader, Skeleton } from "../ui.jsx";

/**
 * Invite friends: the user's own referral link and how many people it brought. Counts only, never names.
 * Copy makes no promise of a reward: there is no automatic one (the owner reads the admin report and decides).
 */
export default function ReferralsPage() {
  const { mode, toast } = useApp();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let off = false;
    referralService.get().then((d) => !off && setData(d)).catch(() => !off && setFailed(true));
    return () => { off = true; };
  }, []);

  const copy = async () => {
    try { await navigator.clipboard.writeText(data.link); }
    catch { toast("Couldn't copy. Select the link and copy it instead.", "error"); return; }
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  const share = async () => {
    try { await navigator.share({ title: "Jingalala", text: "I use Jingalala for my job search. Have a look:", url: data.link }); }
    catch { /* the user closed the share sheet */ }
  };

  return (
    <div className="min-h-full">
      <PageHeader icon={Gift} title="Invite friends" />
      <div className="max-w-[640px] mx-auto p-4 md:p-6 flex flex-col gap-4">
        <section className="rounded-xl border border-line bg-white p-5">
          <h2 className="text-[15px] font-semibold">Your referral link</h2>
          <p className="mt-1.5 text-[13px] text-muted leading-relaxed">
            Share it with friends who are looking for a job. When someone opens it and creates a new account, they are counted as your referral here.
          </p>
          {failed && <p role="alert" className="mt-3 text-[12.5px] text-danger-deep">Couldn't load your link. Reload the page to try again.</p>}
          {!data && !failed && <Skeleton className="mt-4 h-10 w-full" />}
          {data && (
            <>
              <div className="mt-4 flex flex-wrap gap-2">
                <input readOnly aria-label="Your referral link" value={data.link} onFocus={(e) => e.target.select()}
                  className="flex-1 min-w-0 h-10 px-3 rounded-lg border border-line bg-cream text-[13px] font-mono" />
                <Button onClick={copy}>{copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}{copied ? "Copied" : "Copy link"}</Button>
                {typeof navigator !== "undefined" && navigator.share && <Button variant="outline" onClick={share}>Share</Button>}
              </div>
              {mode === "demo" && <p className="mt-2 text-[12px] text-muted">Sample link in the demo workspace. Sign in to get your own.</p>}
            </>
          )}
        </section>

        {data && (
          <section aria-label="Your referrals" className="grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-line bg-white p-4">
              <div className="text-[24px] font-display">{data.signups}</div>
              <div className="text-[12.5px] text-muted">signed up through your link</div>
            </div>
            <div className="rounded-xl border border-line bg-white p-4">
              <div className="text-[24px] font-display">{data.paid}</div>
              <div className="text-[12.5px] text-muted">of them chose a plan</div>
            </div>
          </section>
        )}

        <p className="text-[12px] text-muted leading-relaxed">
          Only new accounts count, and you can't refer yourself. You see how many people joined, never who they are. Opening your link doesn't share anything about you with them.
        </p>
      </div>
    </div>
  );
}
