import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Mail, Clock, MapPin, Phone, Send, CheckCircle2, AlertCircle, UserCheck } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import { IDENTITY, POLICY, SUPPORT_EMAIL, formatAddress, grievanceEmail, operatorName, phoneHref } from "../data/business.js";
import { cn } from "../lib/utils.js";

const iconBox = "w-9 h-9 rounded-md bg-white border border-line flex items-center justify-center text-ink shrink-0";

function Row({ icon: Icon, label, children }) {
  return (
    <div className="flex items-start gap-3">
      <div className={iconBox}><Icon className="w-4 h-4" /></div>
      <div>
        <div className="font-mono text-[11.5px] uppercase tracking-[0.06em] text-muted">{label}</div>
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
  const Heading = page ? "h1" : "h2";
  const address = formatAddress();

  const handleSubmit = (e) => {
    e.preventDefault();
    const { name, email, subject, message } = formData;

    if (!name.trim() || !email.trim() || !message.trim()) {
      setStatus({ type: "error", message: "Please fill in all required fields (Name, Email, Message)." });
      return;
    }
    if (!/^\S+@\S+\.\S+$/.test(email)) {
      setStatus({ type: "error", message: "Please enter a valid email address." });
      return;
    }

    setIsSubmitting(true);
    setStatus({ type: "loading", message: "Opening your email app..." });

    setTimeout(() => {
      setIsSubmitting(false);
      setStatus({
        type: "success",
        message: `Your email app should open with your message to ${SUPPORT_EMAIL} ready to send. If it does not, write to us at ${SUPPORT_EMAIL} directly.`,
      });
      const mailtoUrl = `mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(
        subject || "Jingalala enquiry"
      )}&body=${encodeURIComponent(`Name: ${name}\nEmail: ${email}\n\nMessage:\n${message}`)}`;
      window.location.href = mailtoUrl;
    }, 400);
  };

  const field =
    "w-full h-12 px-3.5 rounded-md border border-line-strong bg-white text-[15px] text-ink placeholder:text-muted focus:border-ink outline-none transition-colors";

  return (
    <Section id="contact" fullWidth className={cn("band", page ? "!pt-14 md:!pt-24" : "band-rule")}>
      <div className="wrap grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-start">
        {/* Left Column: Context & Contact Details */}
        <div className="lg:col-span-5 flex flex-col text-left">
          <p className="kicker"><b>{page ? "Contact" : "06 / Contact"}</b></p>

          <Reveal>
            <Heading className="mt-8 font-display text-section-h2 text-ink">{page ? <>Contact <span className="marker">us.</span></> : <>Get in <span className="marker">touch.</span></>}</Heading>
            <p className="mt-5 font-body text-[16px] text-ink-2 leading-relaxed max-w-[440px]">
              {contact.description}
            </p>

            <div className="mt-8 space-y-4 text-[14px] font-body">
              <Row icon={Mail} label="Support email">
                <a href={`mailto:${SUPPORT_EMAIL}`} className="hover:underline">{SUPPORT_EMAIL}</a>
              </Row>
              {IDENTITY.phone && (
                <Row icon={Phone} label="Phone">
                  <a href={phoneHref()} className="hover:underline">{IDENTITY.phone}</a>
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
        <div className="lg:col-span-7 rounded-md bg-cream-2 border border-line p-6 sm:p-8 text-left">
          <form onSubmit={handleSubmit} noValidate className="space-y-4 font-body">
            <div>
              <label htmlFor="contact-name" className="block text-[13px] font-medium text-ink mb-1.5">
                Full Name <span className="text-danger-deep">*</span>
              </label>
              <input id="contact-name" type="text" required autoComplete="name" value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })} placeholder="Your name" className={field} />
            </div>

            <div>
              <label htmlFor="contact-email" className="block text-[13px] font-medium text-ink mb-1.5">
                Email Address <span className="text-danger-deep">*</span>
              </label>
              <input id="contact-email" type="email" required autoComplete="email" value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })} placeholder="you@example.com" className={field} />
            </div>

            <div>
              <label htmlFor="contact-subject" className="block text-[13px] font-medium text-ink mb-1.5">Subject</label>
              <input id="contact-subject" type="text" value={formData.subject}
                onChange={(e) => setFormData({ ...formData, subject: e.target.value })} placeholder="Billing, cancellation, account..." className={field} />
            </div>

            <div>
              <label htmlFor="contact-message" className="block text-[13px] font-medium text-ink mb-1.5">
                Message <span className="text-danger-deep">*</span>
              </label>
              <textarea id="contact-message" required rows={4} value={formData.message}
                onChange={(e) => setFormData({ ...formData, message: e.target.value })} placeholder="How can we help?"
                className="w-full p-3.5 rounded-md border border-line-strong bg-white text-[15px] text-ink placeholder:text-muted focus:border-ink outline-none transition-colors resize-y" />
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
              <span>{isSubmitting ? "Opening..." : "Send Message"}</span>
              <Send className="w-4 h-4" />
            </button>
            <p className="text-[12px] text-muted text-center">This opens your email app with your message ready to send.</p>
          </form>
        </div>
      </div>
    </Section>
  );
}
