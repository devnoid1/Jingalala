import React from "react";
import { IDENTITY, SUPPORT_EMAIL, formatAddress, operatorName, phoneHref } from "../data/business.js";

/** One line naming who operates the service, for the footer. Renders nothing until the legal name is set. */
export function OperatorLine({ className = "" }) {
  const name = operatorName();
  if (!name) return null;
  const address = formatAddress();
  const ids = [IDENTITY.gstin && `GSTIN ${IDENTITY.gstin}`, IDENTITY.cin && `CIN ${IDENTITY.cin}`].filter(Boolean);
  return (
    <p className={className}>
      Jingalala is operated by <span className="font-medium text-ink">{name}</span>
      {address ? `, ${address}` : ""}
      {ids.length ? `. ${ids.join(" · ")}` : ""}.
    </p>
  );
}

/** Label/value rows (only the ones that are set) used on About and Contact. */
export function identityRows() {
  const rows = [];
  const name = operatorName();
  if (name) rows.push({ label: "Operated by", value: name });
  const address = formatAddress();
  if (address) rows.push({ label: "Registered address", value: address });
  rows.push({ label: "Email", value: SUPPORT_EMAIL, href: `mailto:${SUPPORT_EMAIL}` });
  if (IDENTITY.phone) rows.push({ label: "Phone", value: IDENTITY.phone, href: phoneHref() });
  if (IDENTITY.supportHours) rows.push({ label: "Support hours", value: IDENTITY.supportHours });
  if (IDENTITY.gstin) rows.push({ label: "GSTIN", value: IDENTITY.gstin });
  if (IDENTITY.cin) rows.push({ label: "CIN", value: IDENTITY.cin });
  return rows;
}

export default function IdentityList({ className = "" }) {
  return (
    <dl className={className}>
      {identityRows().map((r) => (
        <div key={r.label} className="flex flex-col sm:flex-row sm:items-baseline sm:gap-4 py-2.5 border-b border-line-soft last:border-0">
        <div key={r.label} className="flex flex-col sm:flex-row sm:gap-4 py-2.5 border-b border-line-soft last:border-0">
          <dt className="sm:w-[170px] shrink-0 text-small text-muted font-body">{r.label}</dt>
          <dd className="text-ui text-ink font-body">
            {r.href ? <a href={r.href} className="underline hover:no-underline inline-flex items-center min-h-[44px]">{r.value}</a> : r.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
