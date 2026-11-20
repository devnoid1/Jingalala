import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Mail, Clock, MapPin, Phone, Send, CheckCircle2, AlertCircle, UserCheck } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import { IDENTITY, POLICY, SUPPORT_EMAIL, formatAddress, grievanceEmail, operatorName, phoneHref } from "../data/business.js";
import { cn } from "../lib/utils.js";

const iconBox = "icon-tile !w-10 !h-10 !rounded-xl";

function Row({ icon: Icon, label, children }) {
  return (
    <div className="flex items-start gap-3">
      <div className={iconBox}><Icon className="w-4 h-4" /></div>
      <div>
        <div className="text-[12.5px] font-medium text-muted">{label}</div>
        <div className="mt-0.5 font-medium text-ink">{children}</div>
      </div>
    </div>
  );
}

/**
 * Contact details and a message form. On the home page it is a section (<h2>); on /contact (`page`) it is the page
 * itself (<h1>) and also lists who operates the service and the grievance officer.
 * The form opens the visitor's own email app with the message filled in: nothing is sent from here, and the page says so.
 */
export default function Contact({ page = false }) {
  const contact = {
    eyebrow: "GET IN TOUCH",
    heading: page ? "Contact Us" : "Get in touch.",
    description: "Have a question about your account, billing or a cancellation? Write to us and a person will reply.",
  };
  const [formData, setFormData] = useState({ name: "", email: "", subject: "", message: "" });
  const [status, setStatus] = useState({ type: "idle", message: "" });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errors, setErrors] = useState({});   // { name, email, message }: shown under each field, the first one gets focus
  const Heading = page ? "h1" : "h2";
  const address = formatAddress();

  const handleSubmit = (e) => {
    e.preventDefault();
    const { name, email, subject, message } = formData;

    const found = {};
    if (!name.trim()) found.name = "Enter your name so we know who to reply to.";
    if (!email.trim()) found.email = "Enter the email address we should reply to.";
    else if (!/^\S+@\S+\.\S+$/.test(email.trim())) found.email = "That email address looks incomplete. It should look like you@example.com.";
    if (!message.trim()) found.message = "Tell us what you need help with.";
    setErrors(found);
    const first = ["name", "email", "message"].find((k) => found[k]);
    if (first) {
      setStatus({ type: "idle", message: "" });
      document.getElementById(`contact-${first}`)?.focus();
      return;
    }

    setIsSubmitting(true);
    setStatus({ type: "loading", message: "Opening your email app…" });

    setTimeout(() => {
      setIsSubmitting(false);
      setStatus({
        type: "success",
        message: `Your email app should open with your message to ${SUPPORT_EMAIL} filled in. Press Send there. If nothing opens, email us at ${SUPPORT_EMAIL} directly.`,
      });
      const mailtoUrl = `mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(
        subject || "Jingalala enquiry"
      )}&body=${encodeURIComponent(`Name: ${name}\nEmail: ${email}\n\nMessage:\n${message}`)}`;
      window.location.href = mailtoUrl;
    }, 400);
  };

  const set = (k) => (e) => { setFormData({ ...formData, [k]: e.target.value }); if (errors[k]) setErrors({ ...errors, [k]: undefined }); };
  const err = (k) => errors[k] && <p id={`contact-${k}-error`} className="mt-1.5 flex items-start gap-1.5 text-[13px] text-danger-deep"><AlertCircle className="w-4 h-4 shrink-0 mt-px" aria-hidden="true" />{errors[k]}</p>;
  const a11y = (k) => ({ "aria-invalid": errors[k] ? "true" : undefined, "aria-describedby": errors[k] ? `contact-${k}-error` : undefined, "aria-required": k !== "subject" ? "true" : undefined });

  const field =
    "w-full h-12 px-4 rounded-xl border border-muted bg-white text-[15px] text-ink placeholder:text-muted focus:border-brand outline-none transition-colors";

  return (
    <Section id="contact" fullWidth className={cn("band", page ? "!pt-10 md:!pt-16" : "band-quiet")}>
      <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-start">
        {/* Left Column: Context & Contact Details */}
        <div className="lg:col-span-5 flex flex-col text-left">
          <Reveal>
            <Heading className="font-display text-section-h2 text-ink">{page ? <>Contact <span className="marker">us.</span></> : <>Get in <span className="marker">touch.</span></>}</Heading>
            <p className="mt-5 font-body text-[16px] text-ink-2 leading-relaxed max-w-[440px]">
              {contact.description}
            </p>

            <div className="mt-8 space-y-4 text-[14px] font-body">
              <Row icon={Mail} label="Support email">
                <a href={`mailto:${SUPPORT_EMAIL}`} className="inline-flex items-center min-h-[44px] hover:underline">{SUPPORT_EMAIL}</a>
              </Row>
              {IDENTITY.phone && (
                <Row icon={Phone} label="Phone">
                  <a href={phoneHref()} className="inline-flex items-center min-h-[44px] hover:underline">{IDENTITY.phone}</a>
                </Row>
              )}
              <Row icon={Clock} label="Response time">
                We reply {POLICY.supportResponse}
                {IDENTITY.supportHours && <span className="block font-normal text-muted">{IDENTITY.supportHours}</span>}
              </Row>
              {(address || operatorName()) && (
                <Row icon={MapPin} label="Registered business">
                  {operatorName() && <span className="block">{operatorName()}</span>}
                  {address && <span className="block font-normal text-muted">{address}</span>}
                </Row>
              )}
              {page && IDENTITY.grievanceOfficer.name && (
                <Row icon={UserCheck} label="Grievance officer">
                  {IDENTITY.grievanceOfficer.name}
                  <a href={`mailto:${grievanceEmail()}`} className="block font-normal text-muted hover:underline">{grievanceEmail()}</a>
                  <span className="block font-normal text-muted">
                    Acknowledged within {POLICY.grievanceAckHours} hours, resolved within {POLICY.grievanceResolveDays} days.
                  </span>
                </Row>
              )}
            </div>

            <p className="mt-8 text-[13px] text-muted font-body leading-relaxed max-w-[420px]">
              For a billing problem or a cancellation, include the email you paid with and your receipt. All payments are final and non-refundable; see our{" "}
              <Link to="/refund" className="link">Refund &amp; Cancellation Policy</Link>{" "}
              and <Link to="/support" className="link">Customer Support</Link> page.
            </p>
          </Reveal>
        </div>

        {/* Right Column: Contact Form */}
        <div className="lg:col-span-7 card-quiet p-6 sm:p-9 text-left">
          <form onSubmit={handleSubmit} noValidate className="space-y-4 font-body">
            <div>
              <label htmlFor="contact-name" className="block text-[13px] font-medium text-ink mb-1.5">
                Full name <span className="text-danger-deep" aria-hidden="true">*</span>
              </label>
              <input id="contact-name" type="text" autoComplete="name" value={formData.name} {...a11y("name")}
                onChange={set("name")} placeholder="Your name" className={field} />
              {err("name")}
            </div>

            <div>
              <label htmlFor="contact-email" className="block text-[13px] font-medium text-ink mb-1.5">
                Email address <span className="text-danger-deep" aria-hidden="true">*</span>
              </label>
              <input id="contact-email" type="email" autoComplete="email" value={formData.email} {...a11y("email")}
                onChange={set("email")} placeholder="you@example.com" className={field} />
              {err("email")}
            </div>

            <div>
              <label htmlFor="contact-subject" className="block text-[13px] font-medium text-ink mb-1.5">Subject</label>
              <input id="contact-subject" type="text" value={formData.subject}
                onChange={(e) => setFormData({ ...formData, subject: e.target.value })} placeholder="Billing, cancellation or account" className={field} />
            </div>

            <div>
              <label htmlFor="contact-message" className="block text-[13px] font-medium text-ink mb-1.5">
                Message <span className="text-danger-deep" aria-hidden="true">*</span>
              </label>
              <textarea id="contact-message" rows={4} value={formData.message} {...a11y("message")}
                onChange={set("message")} placeholder="How can we help?"
                className="w-full p-4 rounded-xl border border-muted bg-white text-[15px] text-ink placeholder:text-muted focus:border-brand outline-none transition-colors resize-y" />
              {err("message")}
            </div>

            {status.message && (
              <div role="status" aria-live="polite"
                className={cn(
                  "p-3 rounded-lg text-[13px] font-medium flex items-start gap-2",
                  status.type === "success" && "bg-success-soft text-success-deep",
                  status.type === "error" && "bg-danger-soft text-danger-deep",
                  status.type === "loading" && "bg-cream-2 text-muted"
                )}>
                {status.type === "success" && <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />}
                {status.type === "error" && <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />}
                <span>{status.message}</span>
              </div>
            )}

            <button type="submit" disabled={isSubmitting}
              className="btn w-full cursor-pointer disabled:opacity-60">
              <span>{isSubmitting ? "Opening your email app…" : "Open in my email app"}</span>
              <Send className="w-4 h-4" />
            </button>
            <p className="text-[12px] text-muted text-center">Nothing is sent from this page. Your email app opens with the message filled in, and you press Send there.</p>
          </form>
        </div>
      </div>
    </Section>
  );
}
