import React, { useEffect, useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { applyService } from "../../services/applyService.js";
import { useApp } from "../AppProvider.jsx";
import { Button, PageHeader, Skeleton } from "../ui.jsx";

const section = "rounded-xl border border-line bg-white p-5";
const control = "mt-1.5 w-full rounded-lg border border-line bg-cream px-3 py-2 text-small text-ink";
const emptyAnswer = { question: "", answer: "", approved: false };

function Field({ label, value, onChange, options, type = "text", ...props }) {
  return (
    <label className="block text-small font-medium">
      {label}
      {options ? (
        <select className={control} value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
          {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
        </select>
      ) : (
        <input className={control} type={type} value={value ?? ""} onChange={(e) => onChange(e.target.value)} {...props} />
      )}
    </label>
  );
}

const profileFields = [
  ["phone", "Phone", "tel"], ["address", "Mailing address"], ["work_auth", "Work authorization"],
  ["salary", "Salary expectation and currency"], ["start_date", "Earliest start date", "date"], ["notice_days", "Notice period (days)", "number"],
];
const binaryOptions = [["", "Choose an answer"], ["true", "Yes"], ["false", "No"]];
const optionalNumber = (value) => value === "" ? null : Number(value);
const demographicFields = [
  ["gender", "Gender"], ["race_ethnicity", "Race or ethnicity"],
  ["veteran_status", "Veteran status"], ["disability_status", "Disability status"],
];

function DemographicForm({ busy, save }) {
  const [answers, setAnswers] = useState(null);
  const [error, setError] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    applyService.demographics()
      .then((data) => { if (active) setAnswers(data); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [reload]);

  if (error) return (
    <div className="mt-3">
      <p role="alert" className="mb-2 text-small text-danger-deep">Couldn’t load your demographic answers.</p>
      <Button variant="outline" disabled={busy} onClick={() => { setError(false); setReload((n) => n + 1); }}>Retry</Button>
    </div>
  );
  if (!answers) return <Skeleton className="mt-3 h-24 w-full" />;
  return (
    <form className="mt-4" onSubmit={(e) => {
      e.preventDefault();
      const payload = Object.fromEntries(Object.entries(answers).filter(([, value]) => value.trim()));
      save(async () => setAnswers(await applyService.saveDemographics(payload)), "Demographic answers saved.");
    }}>
      <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
        {demographicFields.map(([key, label]) => (
          <Field key={key} label={label} value={answers[key]} maxLength={255} placeholder="Prefer not to say"
            onChange={(value) => setAnswers((old) => ({ ...old, [key]: value }))} />
        ))}
      </fieldset>
      <Button type="submit" disabled={busy} className="mt-4">Save demographic answers</Button>
    </form>
  );
}

export default function ApplySettingsPage() {
  const { user } = useApp();
  return <ApplySettingsForm key={user?.id} />;
}

function ApplySettingsForm() {
  const [profile, setProfile] = useState(null);
  const [settings, setSettings] = useState(null);
  const [consents, setConsents] = useState([]);
  const [pendingConsent, setPendingConsent] = useState(null);
  const [answers, setAnswers] = useState(null);
  const [draft, setDraft] = useState(emptyAnswer);
  const [editingAnswer, setEditingAnswer] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    Promise.all([applyService.profile(), applyService.settings(), applyService.consents(), applyService.answers(1)])
      .then(([profileData, settingsData, consentData, answerData]) => {
        if (!active) return;
        setProfile(profileData);
        setSettings({ ...settingsData, blocklist: settingsData.blocklist.join("\n") });
        setConsents(consentData.items);
        setAnswers(answerData);
      })
      .catch(() => { if (active) setLoadError(true); });
    return () => { active = false; };
  }, [reload]);

  async function save(action, message) {
    setBusy(true);
    setFeedback(null);
    try {
      const resultMessage = await action();
      if (resultMessage || message) setFeedback({ message: resultMessage || message });
    } catch (error) {
      setFeedback({ message: error.message || "Something went wrong. Try again.", error: true });
    } finally {
      setBusy(false);
    }
  }

  const updateProfile = (key, value) => setProfile((old) => ({ ...old, [key]: value }));
  const updateSettings = (key, value) => setSettings((old) => ({ ...old, [key]: value }));
  const updateDraft = (key, value) => setDraft((old) => ({ ...old, [key]: value }));
  const changePage = (page) => save(async () => setAnswers(await applyService.answers(page)));
  const demographicConsent = consents.find((item) => item.kind === "eeo");

  function consentCheckbox(item) {
    const checked = pendingConsent?.kind === item.kind ? pendingConsent.granted : Boolean(item.grantedAt);
    return (
      <label key={item.kind} className="mt-3 flex items-start gap-3 text-small">
        <input className="mt-1" type="checkbox" checked={checked} disabled={busy}
          onChange={async (e) => {
            const granted = e.target.checked;
            setPendingConsent({ kind: item.kind, granted });
            await save(async () => {
              const updated = await applyService.saveConsent(item.kind, { version: item.version, granted });
              setConsents((old) => old.map((entry) => entry.kind === updated.kind ? updated : entry));
            }, granted ? "Permission saved." : "Permission withdrawn.");
            setPendingConsent(null);
          }} />
        {item.text}
      </label>
    );
  }

  return (
    <div className="min-h-full">
      <PageHeader icon={SlidersHorizontal} title="Apply settings" />
      <div className="mx-auto flex max-w-3xl flex-col gap-4 p-4 md:p-6">
        <p className="text-small text-muted">Set up the information you use on application forms. Automatic submissions are still in development.</p>
        {loadError ? (
          <section className={section}>
            <p role="alert" className="mb-3 text-small text-danger-deep">Couldn’t load your apply settings.</p>
            <Button onClick={() => { setLoadError(false); setReload((n) => n + 1); }}>Retry</Button>
          </section>
        ) : (!profile || !settings || !answers) ? <Skeleton className="h-48 w-full" /> : (
          <>
            <form className={section} onSubmit={(e) => {
              e.preventDefault();
              save(async () => setProfile(await applyService.saveProfile(profile)), "Apply profile saved.");
            }}>
              <h2 className="text-body font-semibold">Apply profile</h2>
              <p className="mt-1 text-small text-muted">Your work history and skills come from your Resume profile.</p>
              <fieldset disabled={busy} className="mt-4 grid gap-3 sm:grid-cols-2">
                {profileFields.map(([key, label, type]) => (
                  <Field key={key} label={label} value={profile[key]} type={type} min={0} max={key === "notice_days" ? 365 : undefined}
                    maxLength={255} onChange={(value) => updateProfile(key, type === "number" ? optionalNumber(value) : value || null)} />
                ))}
                {[["sponsorship", "Will you need sponsorship?"], ["relocate", "Are you willing to relocate?"]].map(([key, label]) => (
                  <Field key={key} label={label} value={profile[key] === null ? "" : String(profile[key])}
                    options={binaryOptions} onChange={(value) => updateProfile(key, value === "" ? null : value === "true")} />
                ))}
              </fieldset>
              <Button type="submit" disabled={busy} className="mt-4">Save profile</Button>
            </form>

            <form className={section} onSubmit={(e) => {
              e.preventDefault();
              const blocklist = settings.blocklist.split("\n").map((line) => line.trim()).filter(Boolean);
              save(async () => {
                const updated = await applyService.saveSettings({ ...settings, blocklist });
                setSettings({ ...updated, blocklist: updated.blocklist.join("\n") });
              }, "Preferences saved.");
            }}>
              <h2 className="text-body font-semibold">Preferences</h2>
              <fieldset disabled={busy} className="mt-4 grid gap-3 sm:grid-cols-2">
                <Field label="Approval mode" value={settings.mode} onChange={(value) => updateSettings("mode", value)}
                  options={[["review", "Review each"], ["swipe_approves", "Swipe to approve"], ["batch", "Approve a reviewed batch"]]} />
                {[["min_match", "Minimum match (%)", 50, 100], ["daily_cap", "Applications per day", 1, 100],
                  ["cooldown_days", "Days between applications to a company", 0, 365],
                  ["quiet_start_hour", "Quiet hours start (0–23)", 0, 23], ["quiet_end_hour", "Quiet hours end (0–23)", 0, 23]]
                  .map(([key, label, min, max]) => (
                    <Field key={key} label={label} type="number" min={min} max={max} value={settings[key]}
                      required={!key.startsWith("quiet_")} onChange={(value) => updateSettings(key, optionalNumber(value))} />
                  ))}
                <Field label="Time zone" value={settings.timezone} required maxLength={64} onChange={(value) => updateSettings("timezone", value)} />
                <label className="text-small font-medium sm:col-span-2">
                  Blocked employers (one per line)
                  <textarea className={control} rows={3} value={settings.blocklist} onChange={(e) => updateSettings("blocklist", e.target.value)} />
                </label>
              </fieldset>
              <Button type="submit" disabled={busy} className="mt-4">Save preferences</Button>
            </form>

            <section className={section}>
              <h2 className="text-body font-semibold">Application permissions</h2>
              {consents.filter((item) => item.kind !== "eeo").map(consentCheckbox)}
            </section>

            {demographicConsent && (
              <section className={section}>
                <h2 className="text-body font-semibold">Optional demographic answers</h2>
                <p className="mt-1 text-small text-muted">Your saved demographic answers are deleted when you withdraw permission.</p>
                {consentCheckbox(demographicConsent)}
                {demographicConsent.grantedAt && !(pendingConsent?.kind === "eeo" && !pendingConsent.granted) &&
                  <DemographicForm busy={busy} save={save} />}
              </section>
            )}

            <section className={section}>
              <h2 className="text-body font-semibold">Answer bank</h2>
              <ul className="mt-3 divide-y divide-line">
                {answers.items.map((item) => (
                  <li key={item.id} className="flex items-start justify-between gap-3 py-2 text-small">
                    <div className="min-w-0 break-words">
                      <p className="font-medium">{item.question_text}</p>
                      <p className="text-muted">{item.approved ? "Approved for reuse" : "Draft"}</p>
                    </div>
                    <Button variant="outline" disabled={busy} onClick={() => {
                      setEditingAnswer(true);
                      setDraft({ question: item.question_text, answer: item.answer_text, approved: item.approved });
                    }}>Edit</Button>
                  </li>
                ))}
              </ul>
              {answers.total > answers.pageSize && (
                <div className="mb-4 flex gap-2">
                  <Button variant="outline" disabled={busy || answers.page === 1} onClick={() => changePage(answers.page - 1)}>Previous</Button>
                  <Button variant="outline" disabled={busy || answers.page * answers.pageSize >= answers.total} onClick={() => changePage(answers.page + 1)}>Next</Button>
                </div>
              )}
              <form onSubmit={(e) => {
                e.preventDefault();
                save(async () => {
                  const saved = await applyService.saveAnswer(draft);
                  setDraft(emptyAnswer);
                  setEditingAnswer(false);
                  const visible = answers.items.some((item) => item.id === saved.id);
                  if (visible) {
                    setAnswers({ ...answers, items: answers.items.map((item) => item.id === saved.id ? saved : item) });
                  } else {
                    try {
                      setAnswers(await applyService.answers(1));
                    } catch {
                      return "Answer saved. Reload the page to refresh the answer list.";
                    }
                  }
                }, "Answer saved.");
              }} className="mt-3 grid gap-3">
                <Field label="Question" value={draft.question} readOnly={editingAnswer} disabled={busy} required maxLength={500} onChange={(value) => updateDraft("question", value)} />
                <label className="text-small font-medium">
                  Answer
                  <textarea className={control} rows={3} value={draft.answer} disabled={busy} required maxLength={4000}
                    onChange={(e) => updateDraft("answer", e.target.value)} />
                </label>
                <label className="flex items-center gap-2 text-small">
                  <input type="checkbox" checked={draft.approved} disabled={busy} onChange={(e) => updateDraft("approved", e.target.checked)} />
                  Approve this answer for reuse
                </label>
                <div className="flex gap-2">
                  <Button type="submit" disabled={busy}>Save answer</Button>
                  <Button variant="outline" disabled={busy} onClick={() => {
                    setDraft(emptyAnswer);
                    setEditingAnswer(false);
                  }}>{editingAnswer ? "Cancel edit" : "Clear"}</Button>
                </div>
              </form>
            </section>
          </>
        )}
        {feedback && (
          <p role={feedback.error ? "alert" : "status"}
            className={`sticky bottom-3 rounded-lg border border-line bg-white px-4 py-3 text-small shadow-sm ${feedback.error ? "text-danger-deep" : "text-ink"}`}>
            {feedback.message}
          </p>
        )}
      </div>
    </div>
  );
}
