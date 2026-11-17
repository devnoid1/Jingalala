import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Mail, Clock, MapPin, Phone, Send, CheckCircle2, AlertCircle, UserCheck } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import { IDENTITY, POLICY, SUPPORT_EMAIL, formatAddress, grievanceEmail, operatorName, phoneHref } from "../data/business.js";
import { cn } from "../lib/utils.js";

const iconBox = "w-8 h-8 rounded-lg bg-white border border-[#E8E8E8] flex items-center justify-center text-[#161616] shrink-0";

function Row({ icon: Icon, label, children }) {
  return (
    <div className="flex items-start gap-3">
      <div className={iconBox}><Icon className="w-4 h-4" /></div>
      <div>
        <div className="text-[12px] text-[#888888]">{label}</div>
        <div className="font-medium text-[#161616]">{children}</div>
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
    "w-full h-11 px-3.5 rounded-lg border border-[#E8E8E8] bg-[#FDFDFD] text-[14px] text-[#161616] placeholder:text-[#AAAAAA] focus:border-[#141414] focus:bg-white outline-none transition-all";

  return (
    <Section id="contact" className={cn("py-16 md:py-24 bg-[#FAFAFA]", page ? "" : "border-t border-[#F0F0F0]")}>
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-10 lg:gap-16 items-start">
        {/* Left Column: Context & Contact Details */}
        <div className="flex flex-col text-left">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white border border-[#E8E8E8] text-[11.5px] font-body font-medium text-[#626262] tracking-wider uppercase mb-4 w-fit">
            <span>{contact.eyebrow}</span>
          </div>

          <Reveal>
            <Heading className="font-display text-section-h2 text-[#161616] tracking-tight">{contact.heading}</Heading>
            <p className="mt-3.5 font-body text-[15px] sm:text-[16px] text-[#626262] leading-relaxed max-w-[420px]">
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
                {IDENTITY.supportHours && <span className="block font-normal text-[#626262]">{IDENTITY.supportHours}</span>}
              </Row>
              {(address || operatorName()) && (
                <Row icon={MapPin} label="Registered business">
                  {operatorName() && <span className="block">{operatorName()}</span>}
                  {address && <span className="block font-normal text-[#626262]">{address}</span>}
                </Row>
              )}
              {page && IDENTITY.grievanceOfficer.name && (
                <Row icon={UserCheck} label="Grievance officer">
                  {IDENTITY.grievanceOfficer.name}
                  <a href={`mailto:${grievanceEmail()}`} className="block font-normal text-[#626262] hover:underline">{grievanceEmail()}</a>
                  <span className="block font-normal text-[#626262]">
                    Acknowledged within {POLICY.grievanceAckHours} hours, resolved within {POLICY.grievanceResolveDays} days.
                  </span>
                </Row>
              )}
            </div>

            <p className="mt-8 text-[13px] text-[#626262] font-body leading-relaxed max-w-[420px]">
              For a billing problem or a cancellation, include the email you paid with and your receipt. All payments are final and non-refundable; see our{" "}
              <Link to="/refund" className="underline hover:text-[#161616]">Refund &amp; Cancellation Policy</Link>{" "}
              and <Link to="/support" className="underline hover:text-[#161616]">Customer Support</Link> page.
            </p>
          </Reveal>
        </div>

        {/* Right Column: Contact Form */}
        <div className="rounded-2xl bg-white border border-[#E8E8E8] p-6 sm:p-8 shadow-subtle text-left">
          <form onSubmit={handleSubmit} noValidate className="space-y-4 font-body">
            <div>
              <label htmlFor="contact-name" className="block text-[13px] font-medium text-[#161616] mb-1.5">
                Full Name <span className="text-[#D94B4B]">*</span>
              </label>
              <input id="contact-name" type="text" required autoComplete="name" value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })} placeholder="Your name" className={field} />
            </div>

            <div>
              <label htmlFor="contact-email" className="block text-[13px] font-medium text-[#161616] mb-1.5">
                Email Address <span className="text-[#D94B4B]">*</span>
              </label>
              <input id="contact-email" type="email" required autoComplete="email" value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })} placeholder="you@example.com" className={field} />
            </div>

            <div>
              <label htmlFor="contact-subject" className="block text-[13px] font-medium text-[#161616] mb-1.5">Subject</label>
              <input id="contact-subject" type="text" value={formData.subject}
                onChange={(e) => setFormData({ ...formData, subject: e.target.value })} placeholder="Billing, cancellation, account..." className={field} />
            </div>

            <div>
              <label htmlFor="contact-message" className="block text-[13px] font-medium text-[#161616] mb-1.5">
                Message <span className="text-[#D94B4B]">*</span>
              </label>
              <textarea id="contact-message" required rows={4} value={formData.message}
                onChange={(e) => setFormData({ ...formData, message: e.target.value })} placeholder="How can we help?"
                className="w-full p-3.5 rounded-lg border border-[#E8E8E8] bg-[#FDFDFD] text-[14px] text-[#161616] placeholder:text-[#AAAAAA] focus:border-[#141414] focus:bg-white outline-none transition-all resize-y" />
            </div>

            {status.message && (
              <div role="status" aria-live="polite"
                className={cn(
                  "p-3 rounded-lg text-[13px] font-medium flex items-start gap-2",
                  status.type === "success" && "bg-[#DCFCE7] text-[#15803D]",
                  status.type === "error" && "bg-[#FEE2E2] text-[#991B1B]",
                  status.type === "loading" && "bg-[#F2F2F2] text-[#626262]"
                )}>
                {status.type === "success" && <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />}
                {status.type === "error" && <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />}
                <span>{status.message}</span>
              </div>
            )}

            <button type="submit" disabled={isSubmitting}
              className="w-full h-[46px] rounded-full bg-[#141414] text-white text-[14.5px] font-medium transition-all duration-150 hover:bg-[#2A2A2A] active:scale-[0.98] flex items-center justify-center gap-2 cursor-pointer shadow-sm disabled:opacity-60">
              <span>{isSubmitting ? "Opening..." : "Send Message"}</span>
              <Send className="w-4 h-4" />
            </button>
            <p className="text-[12px] text-[#888888] text-center">This opens your email app with your message ready to send.</p>
          </form>
        </div>
      </div>
    </Section>
  );
}
