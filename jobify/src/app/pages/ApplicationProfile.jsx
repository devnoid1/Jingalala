import React, { useState } from "react";
import { BookOpen, BriefcaseBusiness, ChevronDown, CircleCheck, Contact, Globe2, IndianRupee, MapPin } from "lucide-react";
import { Button } from "../ui.jsx";

const groups = [
  [Contact, "Contact & links", "Use a different email or phone for applications, or add a missing link. This won’t change your sign-in.", [
    ["application_email", "Application email", "email", "Email on your résumé"],
    ["phone", "Phone with country code", "tel", "Phone on your résumé"],
    ["linkedin", "LinkedIn profile", "url", "https://linkedin.com/in/…"],
    ["github", "GitHub profile", "url", "https://github.com/…"],
    ["website", "Portfolio or personal site", "url", "https://…"],
  ]],
  [MapPin, "Location & work preferences", "Give your current location here, even if you plan to move. Leave any preference that depends on the role blank.", [
    ["city", "Current city"], ["region", "State or province"], ["country", "Country of residence"],
    ["postal_code", "ZIP or postal code"], ["address", "Mailing address"],
    ["preferred_location", "Preferred work location"], ["rotational_shifts", "Available for 24/7 rotating shifts?", "choice"],
    ["relocate", "Open to relocation?", "choice"], ["hybrid", "Open to hybrid work?", "choice"],
    ["onsite", "Open to on-site work?", "choice"], ["eastern_hours", "Available during US Eastern hours?", "choice"],
    ["pacific_hours", "Available during US Pacific hours?", "choice"],
  ]],
  [BriefcaseBusiness, "Experience & availability", "Enter completed years of work across all roles. Your reason for changing jobs may be shared with multiple employers.", [
    ["current_company", "Current employer"], ["current_title", "Current job title"],
    ["experience_years", "Total years of experience", "number", "", 0, 80],
    ["notice_days", "Notice period in days", "number", "", 0, 365],
    ["currently_employed", "Currently employed?", "choice"], ["serving_notice", "Currently serving notice?", "choice"], ["resigned", "Have you resigned?", "choice"],
    ["last_working_date", "Last working date", "date"], ["start_date", "Earliest start date", "date"],
    ["job_change_reason", "Reason for changing jobs", "textarea"], ["ai_tools", "AI tools you use daily", "textarea"],
  ]],
  [Globe2, "Work authorization & visas", "Keep answers for India and the US separate. Only set a general answer if it applies wherever you apply.", [
    ["india_work_auth", "Authorized to work in India?", "choice"], ["india_sponsorship", "Need sponsorship in India?", "choice"],
    ["us_work_auth", "Authorized to work in the US?", "choice"], ["us_sponsorship", "Need US sponsorship now or later?", "choice"],
    ["us_current_sponsorship", "Need US sponsorship right now?", "choice"],
    ["us_future_sponsorship", "Need US sponsorship in the future?", "choice"],
    ["work_auth", "General work authorization"], ["sponsorship", "General sponsorship required?", "choice"],
  ]],
  [IndianRupee, "Compensation", "Enter annual amounts in whole rupees. Keep fixed and variable pay separate. Use the last field for general salary questions.", [
    ["current_ctc", "Current total CTC (INR)", "number"], ["expected_ctc", "Expected total CTC (INR)", "number"],
    ["fixed_ctc", "Current fixed pay (INR)", "number"], ["variable_ctc", "Current variable pay (INR)", "number"],
    ["current_annual_salary", "Current annual salary (INR)", "number"],
    ["expected_annual_salary", "Expected annual salary (INR)", "number"],
    ["salary", "General salary expectation with currency"],
  ]],
  [BookOpen, "Education", "Use the institution and dates for your highest qualification.", [
    ["school", "School or university"], ["degree", "Highest degree"], ["discipline", "Field of study"],
    ["education_start", "Start year", "number", "", 1900, 2100],
    ["graduation_year", "Graduation year", "number", "", 1900, 2100],
  ]],
];

const control = "mt-1.5 block min-h-11 w-full min-w-0 rounded-lg border border-line bg-white px-3 py-2 text-small font-normal text-ink placeholder:text-muted focus-visible:outline-2 focus-visible:outline-brand";
const present = (value) => value != null && String(value).trim() !== "";
const count = (profile, fields) => fields.filter(([key]) => present(profile[key])).length;
const allFields = groups.flatMap((group) => group[3]);

function ProfileField({ field, value, update }) {
  const [key, label, type = "text", placeholder, min = 0, max = 9999999999] = field;
  const props = { name: key, className: control, value: value ?? "", onChange: (event) => {
    const raw = event.target.value;
    update(key, raw === "" ? null : type === "choice" ? raw === "true" : type === "number" ? Number(raw) : raw);
  } };
  return (
    <label className="flex min-w-0 flex-col justify-end text-small font-medium">
      {label}
      {type === "choice" ? (
        <select {...props}>
          <option value="">Leave unanswered</option><option value="true">Yes</option><option value="false">No</option>
        </select>
      ) : type === "textarea" ? (
        <textarea {...props} rows={3} maxLength={255} />
      ) : (
        <input {...props} type={type} placeholder={placeholder} maxLength={key === "postal_code" ? 20 : type === "email" ? 254 : 255}
          pattern={key === "postal_code" ? "[A-Za-z0-9][A-Za-z0-9 \\-]*" : type === "url" ? "https://.+" : undefined}
          {...(type === "number" ? { min, max, step: 1 } : {})} />
      )}
    </label>
  );
}

export function ApplicationProfile({ profile, update, busy, submit }) {
  const [dirty, setDirty] = useState(false);
  const filled = count(profile, allFields);
  const invalidYears = profile.graduation_year && profile.education_start > profile.graduation_year;
  return (
    <form className="min-w-0 overflow-hidden rounded-xl border border-line bg-white"
      onSubmit={(event) => { event.preventDefault(); if (!invalidYears && !busy) submit(() => setDirty(false)); }}
      onInvalidCapture={(event) => { const section = event.target.closest("details"); if (section) section.open = true; }}>
      <div className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-lead">Application profile</h2>
          <span className="text-small font-medium text-brand" aria-live="polite">{filled} of {allFields.length} answers</span>
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-cream-2" aria-hidden="true">
          <div className="h-full rounded-full bg-brand motion-safe:transition-[width]" style={{ width: (100 * filled / allFields.length) + "%" }} />
        </div>
        <p className="mt-3 text-small text-muted">All fields are optional. These details fill gaps or override your résumé. Saved answers to the exact question take priority.</p>
      </div>
      <fieldset className="min-w-0" disabled={busy}>
        {groups.map(([Icon, title, note, fields], i) => {
          const answered = count(profile, fields);
          return (
            <details key={title} open={i === 0} className="group border-t border-line">
              <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 px-4 py-3 text-small font-medium hover:bg-cream focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand sm:px-5 [&::-webkit-details-marker]:hidden">
                <Icon size={18} className="shrink-0 text-brand" aria-hidden="true" />
                <span className="flex-1">{title}</span>
                {answered === fields.length ? <CircleCheck aria-label="Complete" size={17} className="text-brand" /> :
                  <span className="text-caption tabular-nums text-muted">{answered}/{fields.length}</span>}
                <ChevronDown size={16} className="group-open:rotate-180 motion-safe:transition-transform" aria-hidden="true" />
              </summary>
              <div className="px-4 pb-5 sm:px-5">
                <p className="mb-4 text-small text-muted">{note}</p>
                <div className="grid gap-4 sm:grid-cols-2">
                  {fields.map((field) => <ProfileField key={field[0]} field={field} value={profile[field[0]]}
                    update={(key, value) => { setDirty(true); update(key, value); }} />)}
                </div>
              </div>
            </details>
          );
        })}
      </fieldset>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-cream px-4 py-3 sm:px-5">
        {invalidYears ? <span role="alert" className="text-small text-danger-deep">Graduation year must be at least the start year.</span>
          : <span className="text-small text-muted">{dirty ? "Unsaved changes" : "You can update these answers anytime."}</span>}
        <Button type="submit" className="min-h-11 max-sm:w-full" disabled={busy || Boolean(invalidYears)}>Save profile</Button>
      </div>
    </form>
  );
}
