/**
 * Legal copy. Every statement here must match what the product actually does (see CLAUDE.md §9:
 * inbox, Gmail send/read, resume studio, founder unlock, Dodo billing). When behaviour changes, change this too.
 * Deliberately absent: a legal entity name, postal address and governing law. Add them once the business
 * entity exists; do not invent them.
 */
import { SUPPORT_EMAIL } from "./siteContent.js";

const UPDATED = "15 November 2026";

export const PRIVACY = {
  title: "Privacy Policy",
  updated: UPDATED,
  intro:
    "Jingalala helps you find jobs, tailor resumes, track applications and reach the right people. This policy explains what we collect, why, who we share it with, and the choices you have. We collect only what the features you use need.",
  sections: [
    {
      heading: "What we collect",
      items: [
        "Account details from our sign-in provider: your name, email address and profile photo.",
        "What you give us: your resume or profile text, your job preferences, notes on applications, portfolio content, and your answers in the welcome flow.",
        "Optional contact details from the welcome flow: a WhatsApp number and a portfolio link, only if you enter them. We store the number as you typed it, we do not verify it, and we do not share it with employers or anyone else.",
        "Your activity: jobs you save or mark as applied, applications on your board, founders you unlock, and your credit balance and payment status.",
        "Mail handled by your Jingalala address: messages sent to your personal Jingalala inbox address (name.xxxx@mail.jingalala.work), and the replies you send from it.",
        "Technical data: request logs with a trace ID, error details, IP address and browser type, kept for security and debugging.",
      ],
    },
    {
      heading: "How we use it",
      items: [
        "To run the product: show jobs, score your match, build tailored resumes, track applications and move cards when a reply arrives.",
        "To charge and protect your account: credits, payments, abuse and fraud prevention, rate limits.",
        "To contact you about your account, such as a new-reply notice that contains a link only, never the message body.",
        "To send product updates by email only if you ticked the optional updates box in the welcome flow. Your consent to this policy and our terms is recorded with the date and time.",
        "We do not sell your personal data and we do not use it for advertising.",
      ],
    },
    {
      heading: "Gmail and Google user data",
      paragraphs: [
        "Connecting Gmail is optional and each connection is separate. We request the narrowest scope the feature needs.",
      ],
      items: [
        "Send from my Gmail (scope gmail.send): lets you send an email you wrote from your own Gmail account. We send only when you click Send and confirm. We cannot read your mailbox with this permission. We keep a record of what was sent (recipient, subject, time) so you can see it and so we can enforce the daily limit.",
        "Read replies (scope gmail.readonly, only if you connect it): we look for messages that relate to your own applications. We store only messages that match your applications, not your whole mailbox, and they move your cards forward only.",
        "Your Google refresh token is encrypted at rest. You can disconnect at any time in the app, which revokes the token; disconnecting the read connection also deletes the stored message bodies.",
        "Jingalala's use and transfer of information received from Google APIs will adhere to the Google API Services User Data Policy, including the Limited Use requirements. We use Google user data only to provide the features you asked for. We do not transfer it to others except as needed to provide those features or to comply with law, we do not use it for advertising, and no person reads it unless you ask us to for support, it is needed for security or abuse investigation, or the law requires it. We do not use it to train AI models.",
      ],
    },
    {
      heading: "AI features and your resume",
      paragraphs: [
        "A quick read of an uploaded resume runs on our server and saves a structured profile to your account; we do not keep the original file or extracted text after the read. If an AI check is available, the extracted text is held in a task record while it runs, sent to the model provider, and removed when the task finishes. Tailoring also sends your structured profile and the job posting to a third-party AI model. Free-tier model providers can keep and review prompts, so do not submit anything you would not want a provider to see. We check generated resume lines against your own profile and remove claims it does not support, but you are responsible for what you send to an employer.",
      ],
    },
    {
      heading: "Who we share data with",
      paragraphs: ["We use service providers to run Jingalala. They process data only to provide their service to us:"],
      items: [
        "Supabase: sign-in and session management (the sign-in providers we offer, such as Google, share your name and email with us).",
        "Dodo Payments: checkout and billing, as merchant of record. We never see or store your card details.",
        "OpenRouter and the model providers behind it: AI resume features, as described above.",
        "Cloudflare: receives mail addressed to your Jingalala inbox and passes it to us.",
        "Google: only when you connect Gmail, to send or read mail on your behalf.",
        "Our hosting, database and email-delivery providers.",
        "Authorities or other parties when the law requires it, or to protect the rights and safety of users and the service.",
      ],
    },
    {
      heading: "Job and founder data",
      paragraphs: [
        "Job listings come from public job feeds and employer career pages. Company and founder information comes from public sources and datasets. Emails shown for founders are not verified. If you are listed and want to be removed, email us and we will remove you.",
      ],
    },
    {
      heading: "Retention and deletion",
      paragraphs: [
        "We keep your data while your account is active. You can delete your account, or email us to ask for your data to be deleted, and we will delete your personal data from our systems and tell you when it is done. You can also ask for a copy of what we hold. Payment and tax records may be kept as long as the law requires. Backups and logs age out on a rolling basis.",
      ],
    },
    {
      heading: "Your choices and rights",
      items: [
        "Access, correct or export your data: edit most of it in the app, or email us for the rest.",
        "Delete your account or any Google connection at any time.",
        "Depending on where you live, you may have further rights, such as objecting to processing or complaining to a data-protection authority. Email us and we will respond.",
      ],
    },
    {
      heading: "Security",
      paragraphs: [
        "Traffic is encrypted in transit, sensitive tokens are encrypted at rest, and access to each person's data is limited to that person's account. No system is perfectly secure. If we learn of a breach affecting you, we will tell you as the law requires.",
      ],
    },
    {
      heading: "Children",
      paragraphs: ["Jingalala is not for anyone under 16, and we do not knowingly collect their data."],
    },
    {
      heading: "Changes",
      paragraphs: [
        `We will update this page and its date when practices change, and tell you by email or in the app if the change is significant. Contact: ${SUPPORT_EMAIL}.`,
      ],
    },
  ],
};

export const TERMS = {
  title: "Terms of Service",
  updated: UPDATED,
  intro:
    "By creating an account or using Jingalala you agree to these terms. If you do not agree, do not use the service.",
  sections: [
    {
      heading: "The service",
      paragraphs: [
        "Jingalala provides job search, resume tailoring, application tracking, an application inbox, founder contact lookup and related tools. We do not apply to jobs for you and we do not send email unless you press Send. We are not an employer or recruiter and do not guarantee interviews, offers or any outcome.",
      ],
    },
    {
      heading: "Your account",
      items: [
        "You must be at least 16 and give accurate information. Keep your sign-in secure; you are responsible for activity on your account.",
        "One person per account. Do not share or resell access.",
      ],
    },
    {
      heading: "Credits and payments",
      items: [
        "Some actions cost credits (for example resume tailoring, founder unlock and contact lookup). The cost is shown before you spend and is decided by our servers.",
        "Paid plans are billed through Dodo Payments, our merchant of record, and renew until cancelled. Prices and taxes are shown at checkout. When the service is in test mode, no real charge is made.",
        "Credits are refunded automatically when a paid task fails or produces nothing. Otherwise credits and payments are non-refundable except where the law requires. Contact us if something went wrong.",
      ],
    },
    {
      heading: "Your content and what you send",
      items: [
        "You keep ownership of your resume, profile and notes. You give us permission to process them to provide the service, including sending them to the AI model providers described in the Privacy Policy.",
        "You are responsible for the accuracy of your resume and for every email you send. Review generated text before you use it; do not claim experience you do not have.",
        "Outreach must be relevant, honest and lawful. No spam, bulk unsolicited mail, harassment, impersonation or misleading messages. Sending is capped per day and may be limited or stopped if it looks abusive.",
      ],
    },
    {
      heading: "Acceptable use",
      items: [
        "Do not scrape, resell or bulk-export our data, probe or disrupt the service, bypass credits or limits, or use it to break the law or others' rights.",
        "Founder and contact details, including emails, may be unverified or incomplete. Use them respectfully and in line with the anti-spam and privacy laws that apply to you.",
        "We may suspend or end accounts that break these terms.",
      ],
    },
    {
      heading: "Third-party services",
      paragraphs: [
        "Job listings, company data and links come from third parties. We do not control and are not responsible for them, for postings that are out of date or inaccurate, or for what an employer does. Google and other sign-ins you connect are subject to their own terms.",
      ],
    },
    {
      heading: "Availability and changes",
      paragraphs: [
        "We work to keep Jingalala running but provide it as is, without warranties of any kind, and features may change or be removed. We may update these terms; continuing to use the service after a change means you accept it.",
      ],
    },
    {
      heading: "Liability",
      paragraphs: [
        "To the extent the law allows, Jingalala is not liable for indirect or consequential loss, lost opportunities or lost data, and our total liability for any claim is limited to what you paid us in the 12 months before it. Nothing here limits liability that cannot be limited by law.",
      ],
    },
    {
      heading: "Ending your use",
      paragraphs: [
        `You can stop using Jingalala and delete your account at any time. Questions or notices: ${SUPPORT_EMAIL}.`,
      ],
    },
  ],
};
