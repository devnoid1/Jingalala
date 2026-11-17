/**
 * Legal copy. Every statement here must match what the product actually does (see CLAUDE.md §9:
 * inbox, Gmail send/read, resume studio, founder unlock, Dodo billing). When behaviour changes, change this too.
 * Who operates the service and the commercial numbers (refund window, response times) come from data/business.js;
 * nothing about the business is invented here. Entity name, address and governing law appear only once they are set.
 */
import {
  SUPPORT_EMAIL, IDENTITY, POLICY, formatAddress, operatorName, grievanceEmail,
} from "./business.js";
import { PLANS } from "./plans.js";

const UPDATED = "17 November 2026";

const PRO = PLANS.find((p) => p.id === "pro");
const FREE = PLANS.find((p) => p.id === "free");
const usd = (n) => `$${n}`;
const n = (v) => v.toLocaleString("en-US");
const operator = operatorName();
const partner = POLICY.paymentPartner;
const maxUsedMonthly = Math.floor((PRO.credits * POLICY.refundMaxUsedPercent) / 100);
const maxUsedYearly = Math.floor((PRO.credits * 12 * POLICY.refundMaxUsedPercent) / 100);

const operatedBy = operator
  ? [`Jingalala is operated by ${operator}${formatAddress() ? `, ${formatAddress()}` : ""}.`]
  : [];

export const PRIVACY = {
  title: "Privacy Policy",
  updated: UPDATED,
  intro:
    "Jingalala helps you find jobs, tailor resumes, track applications and reach the right people. This policy explains what we collect, why, who we share it with, and the choices you have. We collect only what the features you use need.",
  sections: [
    ...(operator
      ? [{
          heading: "Who we are",
          paragraphs: [
            `${operatedBy[0]} We decide how and why the personal data described here is used. You can reach us at ${SUPPORT_EMAIL}${IDENTITY.phone ? ` or ${IDENTITY.phone}` : ""}.`,
          ],
        }]
      : []),
    {
      heading: "What we collect",
      items: [
        "Account details from our sign-in provider: your name, email address and profile photo.",
        "What you give us: your resume or profile text, your job preferences, notes on applications, portfolio content, and your answers in the welcome flow.",
        "Optional contact details from the welcome flow: a WhatsApp number and a portfolio link, only if you enter them. We store the number as you typed it, we do not verify it, and we do not share it with employers or anyone else.",
        "Your activity: jobs you save or mark as applied, applications on your board, founders you unlock, and your credit balance and payment status.",
        `Billing details from our payment partner: your name, email, billing country, plan, payment status and the payment and subscription IDs. We never see or store your card number; ${partner} collects it on its own checkout page.`,
        "Mail handled by your Jingalala address: messages sent to your personal Jingalala inbox address (name.xxxx@mail.jingalala.work), and the replies you send from it.",
        "Technical data: request logs with a trace ID, error details, IP address and browser type, kept for security and debugging.",
      ],
    },
    {
      heading: "How we use it",
      items: [
        "To run the product: show jobs, score your match, build tailored resumes, track applications and move cards when a reply arrives.",
        "To charge and protect your account: credits, payments, abuse and fraud prevention, rate limits.",
        "To contact you about your account, such as a new-reply notice that contains a link only, never the message body, and to answer your support requests.",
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
        `${partner}: checkout and billing, as ${POLICY.paymentPartnerRole}. It receives your name, email and billing details to take payment and issue receipts.`,
        "OpenRouter and the model providers behind it: AI resume features, as described above.",
        "Cloudflare: receives mail addressed to your Jingalala inbox and passes it to us.",
        "Google: only when you connect Gmail, to send or read mail on your behalf.",
        "Our hosting, database and email-delivery providers.",
        "Authorities or other parties when the law requires it, or to protect the rights and safety of users and the service.",
      ],
    },
    {
      heading: "Where your data is processed",
      paragraphs: [
        "Our main database and application servers are in Mumbai, India. Some providers listed above, such as sign-in, AI model providers, email delivery and Google, may process data in other countries. We choose providers that protect data in transit and limit what they receive to what the feature needs.",
      ],
    },
    {
      heading: "Job and founder data",
      paragraphs: [
        "Job listings come from public job feeds and employer career pages. Company and founder information comes from public sources and datasets. Emails shown for founders are not verified. If you are listed and want to be removed, email us and we will remove you.",
      ],
    },
    {
      heading: "Cookies and browser storage",
      paragraphs: [
        "We use only what the service needs: your sign-in session and a few preferences stored in your browser. We do not use advertising cookies, and we do not load third-party analytics or tracking scripts on this website.",
      ],
    },
    {
      heading: "Retention and deletion",
      paragraphs: [
        "We keep your data while your account is active. You can delete your account in the app (account menu), or email us to ask for your data to be deleted, and we will delete your personal data from our systems and tell you when it is done. You can also ask for a copy of what we hold. Payment and tax records may be kept as long as the law requires. Backups and logs age out on a rolling basis.",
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
      heading: "Privacy requests and complaints",
      paragraphs: [
        `Email ${SUPPORT_EMAIL} for any privacy request or complaint${IDENTITY.phone ? `, or call ${IDENTITY.phone}` : ""}. ${IDENTITY.grievanceOfficer.name ? `Our grievance officer is ${IDENTITY.grievanceOfficer.name} (${grievanceEmail()}). ` : ""}We acknowledge complaints within ${POLICY.grievanceAckHours} hours and aim to resolve them within ${POLICY.grievanceResolveDays} days.`,
      ],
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
    `By creating an account or using Jingalala you agree to these terms. If you do not agree, do not use the service.${operator ? ` The service is operated by ${operator}.` : ""}`,
  sections: [
    {
      heading: "The service",
      paragraphs: [
        "Jingalala is a digital service delivered online. It provides job search, resume tailoring, application tracking, an application inbox, founder contact lookup and related tools. We do not apply to jobs for you and we do not send email unless you press Send. We are not an employer or recruiter and do not guarantee interviews, offers or any outcome.",
      ],
    },
    {
      heading: "Your account and your obligations",
      items: [
        "You must be at least 16 and give accurate information. Keep your sign-in secure; you are responsible for activity on your account.",
        "One person per account. Do not share or resell access.",
        "You keep ownership of your resume, profile and notes. You give us permission to process them to provide the service, including sending them to the AI model providers described in the Privacy Policy.",
        "You are responsible for the accuracy of your resume and for every email you send. Review generated text before you use it; do not claim experience you do not have.",
        "Outreach must be relevant, honest and lawful. No spam, bulk unsolicited mail, harassment, impersonation or misleading messages. You are the sender of every email you send and must follow the anti-spam and privacy laws that apply to you and to the person you write to.",
      ],
    },
    {
      heading: "Plans, credits and billing",
      items: [
        `There is a Free plan and one paid plan, Pro. Free gives a one-time balance of ${FREE.credits} credits. Pro costs ${usd(PRO.monthly)} per month or ${usd(PRO.yearly)} per year and adds ${n(PRO.credits)} credits for each month of the plan (a yearly payment adds twelve months of credits at once).`,
        `Some actions cost credits (for example resume tailoring and founder unlock). The cost is shown before you spend it and is decided by our servers. Credits have no cash value, cannot be transferred or sold, and do not expire while your account is active.`,
        `Prices are in ${POLICY.currency}. Paid plans are billed in advance through ${partner}, ${POLICY.paymentPartnerRole}, and renew automatically every month or year until cancelled. Taxes are added at checkout where they apply. If a renewal payment fails, your Pro access may be paused until it succeeds.`,
        "We will tell you before a price change and it applies from your next renewal, not to a period you have already paid for.",
        "Credits are refunded automatically when a paid task fails or produces nothing.",
        "You can cancel at any time and may be eligible for a refund as set out in the Refund & Cancellation Policy, which is part of these terms.",
      ],
    },
    {
      heading: "Acceptable use",
      items: [
        "Do not scrape, resell or bulk-export our data, probe or disrupt the service, bypass credits or limits, or use it to break the law or others' rights.",
        "Founder and contact details, including emails, may be unverified or incomplete. Use them respectfully, for individual and relevant messages, and in line with the anti-spam and privacy laws that apply to you.",
        "Sending is capped per day and may be limited or stopped if it looks abusive. We may suspend or end accounts that break these terms.",
      ],
    },
    {
      heading: "Service limitations",
      items: [
        "AI output can be wrong or incomplete. We check generated resume lines against your own profile and remove claims it does not support, but we cannot promise that any output is accurate, suitable or will get you a response.",
        "Job listings, company data and links come from third parties. They can be out of date, inaccurate or removed, and we do not control what an employer does. Match scores are estimates.",
        "Sending limits, rate limits and credit costs can change. Features can change or be removed.",
        "Google and other sign-ins you connect are subject to their own terms.",
      ],
    },
    {
      heading: "Availability and changes",
      paragraphs: [
        "We work to keep Jingalala running but provide it as is, without warranties of any kind. We may update these terms; continuing to use the service after a change means you accept it, and we will tell you about significant changes by email or in the app.",
      ],
    },
    {
      heading: "Liability",
      paragraphs: [
        "To the extent the law allows, Jingalala is not liable for indirect or consequential loss, lost opportunities or lost data, and our total liability for any claim is limited to what you paid us in the 12 months before it. Nothing here limits liability that cannot be limited by law.",
      ],
    },
    ...(IDENTITY.governingLaw || IDENTITY.jurisdiction
      ? [{
          heading: "Governing law",
          paragraphs: [
            `${IDENTITY.governingLaw ? `These terms are governed by ${IDENTITY.governingLaw}.` : ""}${IDENTITY.jurisdiction ? ` Disputes that cannot be settled by talking to us first go to ${IDENTITY.jurisdiction}.` : ""}`.trim(),
          ],
        }]
      : []),
    {
      heading: "Ending your use",
      paragraphs: [
        `You can stop using Jingalala and delete your account at any time. Questions or notices: ${SUPPORT_EMAIL}.`,
      ],
    },
  ],
};

export const REFUND = {
  title: "Refund & Cancellation Policy",
  updated: UPDATED,
  intro:
    "You can cancel Jingalala at any time. This page explains how to cancel, when we refund, how to ask, and how long it takes. It applies to the Pro plan; the Free plan is free and has nothing to refund.",
  highlights: [
    ["Cancel any time", "You will not be charged again once your cancellation is in. There is no cancellation fee."],
    [`${POLICY.refundWindowDays}-day refund`, `Ask within ${POLICY.refundWindowDays} days of your first Pro payment, having used no more than ${POLICY.refundMaxUsedPercent}% of the credits it added, and we refund it in full.`],
    ["Failed tasks", "Credits are given back automatically when a paid task fails or produces nothing."],
    ["How long", `We decide within ${POLICY.refundDecisionBusinessDays} business days. Money reaches your original payment method in ${POLICY.refundPayoutBusinessDays} business days.`],
  ],
  sections: [
    {
      heading: "How to cancel",
      items: [
        `Yourself, any time: open the ${partner} customer portal at ${POLICY.customerPortalUrl}, sign in with the email you paid with, open Subscriptions and choose Cancel.`,
        `By email: write to ${SUPPORT_EMAIL} from your Jingalala account email with the subject "Cancel subscription". We cancel it within ${POLICY.cancelByEmailBusinessDays} business days and confirm by email. Send it at least ${POLICY.cancelByEmailBusinessDays} business days before your renewal date to be sure it takes effect first.`,
        "To avoid the next charge, cancel before your renewal date. Deleting your Jingalala account does not by itself stop a subscription; cancel it first.",
      ],
    },
    {
      heading: "What happens when you cancel",
      items: [
        "You will not be charged again.",
        "When the cancellation takes effect you move to the Free plan. You can keep using Free and sign in as before.",
        "Credits already in your balance stay in your account.",
      ],
    },
    {
      heading: "When you are eligible for a refund",
      items: [
        `First payment: within ${POLICY.refundWindowDays} days of your first Pro payment, if you have used no more than ${POLICY.refundMaxUsedPercent}% of the credits that payment added (${n(maxUsedMonthly)} credits on a monthly plan, ${n(maxUsedYearly)} on a yearly plan). Refund: the full amount.`,
        "Duplicate or accidental charge: you were charged twice for the same period, or charged after you cancelled in time. Refund: the extra or wrongly taken amount.",
        `Not delivered: you paid but Pro and its credits did not appear on your account and we could not fix it within ${POLICY.deliveryFixBusinessDays} business days of you telling us. Refund: the full amount.`,
        "Where the law gives you a right to a refund, that right is not affected by this policy.",
      ],
    },
    {
      heading: "When we do not refund",
      items: [
        "A renewal you did not cancel before it was charged, unless it is one of the cases above.",
        "The unused part of a billing period after you cancel. Pro features end when the cancellation takes effect; no part of the period is refunded.",
        `A first payment where more than ${POLICY.refundMaxUsedPercent}% of its credits are already used, or a request made after ${POLICY.refundWindowDays} days.`,
        "Disagreement with the content of an AI-generated result, or not getting interviews or offers. We do not guarantee outcomes.",
        "An account closed for breaking the Terms of Service.",
      ],
    },
    {
      heading: "How to ask for a refund",
      items: [
        `Email ${SUPPORT_EMAIL} from your account email with the subject "Refund request", or use the form on the Contact page.`,
        "Include the date and amount of the payment and the receipt or payment ID from the email you received when you paid. Tell us briefly why.",
        `We reply ${POLICY.supportResponse} and decide within ${POLICY.refundDecisionBusinessDays} business days of having what we need.`,
      ],
    },
    {
      heading: "How refunds are paid",
      items: [
        `Refunds go back to the card or method you paid with, through ${partner}. We cannot send them anywhere else.`,
        `Once approved, it usually reaches you in ${POLICY.refundPayoutBusinessDays} business days, depending on your bank or card issuer. Your statement may show it under the payment partner's name.`,
        "The refund includes any tax charged on that payment. If your bank converted currency, the amount you get back can differ slightly with exchange rates; we cannot control that.",
      ],
    },
    {
      heading: "Credits",
      paragraphs: [
        "When a paid task fails, times out or produces nothing, the credits it cost are returned to your balance automatically. Credits have no cash value and are not paid out as money.",
      ],
    },
    {
      heading: "Disputes and chargebacks",
      paragraphs: [
        "If you think a charge is wrong, please write to us first; we usually fix it faster than a bank dispute. If a chargeback is filed we may pause the account while it is looked into.",
      ],
    },
  ],
};

export const DELIVERY = {
  title: "Delivery Policy",
  updated: UPDATED,
  intro:
    "Jingalala is a digital service delivered online. Nothing is shipped, so there are no shipping charges and no delivery address is needed. This page explains what you receive, when, and what to do if it does not arrive.",
  highlights: [
    ["Free plan", `Available as soon as you sign in, with ${FREE.credits} credits.`],
    ["Pro plan", `Active in your account shortly after payment is confirmed, with ${n(PRO.credits)} credits for each month you paid for.`],
    ["Access", "In your browser at jingalala.work. No download or installation."],
    ["Problem?", `Tell us and we will fix it or refund you within ${POLICY.deliveryFixBusinessDays} business days.`],
  ],
  sections: [
    {
      heading: "What you receive",
      items: [
        `Free: an account with ${FREE.credits} credits, the job board, the application board, the resume and portfolio builder, and a personal Jingalala inbox address for replies.`,
        `Pro: everything in Free, plus ${n(PRO.credits)} credits for every month you have paid for (a yearly payment adds ${n(PRO.credits * 12)} credits at once), company dossiers, cold email drafts to startup founders, and outreach to HR teams at larger companies.`,
        "A payment receipt by email from our payment partner.",
      ],
    },
    {
      heading: "When you receive it",
      items: [
        "Your plan and credits are applied automatically when our payment partner confirms your payment. This is usually within a few minutes.",
        "Each monthly renewal adds that month's credits when the renewal payment is confirmed.",
        "Open the app and refresh the page if Pro is not showing yet.",
      ],
    },
    {
      heading: "How you access it",
      paragraphs: [
        "Sign in at jingalala.work with the Google account you used to sign up. The service runs in a current desktop or mobile browser.",
      ],
    },
    {
      heading: "If something is missing",
      paragraphs: [
        `If Pro or its credits have not appeared after 30 minutes, email ${SUPPORT_EMAIL} with the email you paid with and your receipt. If we cannot fix it within ${POLICY.deliveryFixBusinessDays} business days, we refund the payment in full, as described in the Refund & Cancellation Policy.`,
      ],
    },
    {
      heading: "No physical goods",
      paragraphs: [
        "We do not ship physical items, so shipping times, couriers, customs and returns of goods do not apply.",
      ],
    },
  ],
};
