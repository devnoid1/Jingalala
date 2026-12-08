/**
 * Legal copy. Every statement here must match what the product actually does (see CLAUDE.md §9:
 * inbox, Gmail send/read, resume studio, founder unlock, Dodo billing). When behaviour changes, change this too.
 * Who operates the service and the commercial numbers (refund window, response times) come from data/business.js;
 * nothing about the business is invented here. Entity name, address and governing law appear only once they are set.
 */
import {
  SUPPORT_EMAIL, IDENTITY, POLICY, formatAddress, operatorName, grievanceEmail,
} from "./business.js";
import { WELCOME_CREDITS, ONE_TIME_DAYS, PLANS } from "./plans.js";

const UPDATED = "22 November 2026";

const BASIC = PLANS.find((p) => p.id === "basic");
const PRO = PLANS.find((p) => p.id === "pro");
const usd = (v) => `$${v}`;
const n = (v) => v.toLocaleString("en-US");
const operator = operatorName();
const partner = POLICY.paymentPartner;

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
        "Welcome credits: to give the free starting credits only once per email address, we keep a one-way hash of your email address after the credits are given, even if you delete your account. It cannot be turned back into your address.",
        "Referrals: if you sign up through someone's referral link, we record that their link brought you, and whether your account goes on to pay. The person who shared the link sees only counts (how many people signed up and how many paid), never your name or email. If you share your own link, we record the accounts it brought.",
        `Billing details from our payment partner: your name, email, billing country, plan, payment status and the payment and subscription IDs. We never see or store your card number; ${partner} collects it on its own checkout page.`,
        "Mail handled by your Jingalala address: messages sent to your personal Jingalala inbox address (name.xxxx@mail.jingalala.work), and the replies you send from it.",
        "Technical data: request logs with a trace ID, error details, IP address and browser type, kept for security and debugging.",
        "When PostHog analytics is enabled: page paths, product events, API route templates, response status and duration, plus a pseudonymous browser or account identifier. We do not send request bodies, search text, resumes, messages, email addresses, or AI prompts and responses to PostHog.",
      ],
    },
    {
      heading: "How we use it",
      items: [
        "To run the product: show jobs, score your match, build tailored resumes, track applications and move cards when a reply arrives.",
        "To charge and protect your account: credits, payments, abuse and fraud prevention, rate limits.",
        "To understand which pages and product workflows are used and to measure application/API reliability through PostHog.",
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
        "Reading your Gmail: Jingalala does not ask to read your mailbox and does not request the gmail.readonly scope. Replies reach you through your Jingalala job inbox address instead. If that ever changes, this policy will be updated before any such connection is offered, and it would need your separate consent.",
        "Your Google refresh token is encrypted at rest. You can disconnect at any time in the app (Write email, then Disconnect Gmail), which revokes the token at Google. You can also remove Jingalala at myaccount.google.com/permissions.",
        "Jingalala's use and transfer of information received from Google APIs will adhere to the Google API Services User Data Policy, including the Limited Use requirements. We use Google user data only to provide the features you asked for. We do not transfer it to others except as needed to provide those features or to comply with law, we do not use it for advertising, and no person reads it unless you ask us to for support, it is needed for security or abuse investigation, or the law requires it. We do not use it to train AI models.",
      ],
    },
    {
      heading: "AI features and your resume",
      paragraphs: [
        "A quick read of an uploaded resume runs on our server and saves a structured profile to your account; we do not keep the original file or extracted text after the read. If an AI check is available, the extracted text is held in a task record while it runs, sent to the model provider, and removed when the task finishes. Tailoring also sends your structured profile and the job posting to a third-party AI model. Free-tier model providers can keep and review prompts, so do not submit anything you would not want a provider to see. We check generated resume lines against your own profile and remove claims it does not support, but you are responsible for what you send to an employer.",
        "Interview prep: to prepare you for one job, the posting and your resume profile are sent to the model provider. Practice answers you type or dictate are stored in your account so you can see your progress, and are sent to the model provider only when you ask for feedback. Dictation uses your browser's own speech service; Jingalala does not record or store audio. Deleting your account deletes your prep packs and practice answers.",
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
        "PostHog: product usage and API performance analytics. The project region is determined by the PostHog host configured for the service and may be outside India.",
        "Google: only when you connect Gmail, to send or read mail on your behalf.",
        "Our hosting, database and email-delivery providers.",
        "Authorities or other parties when the law requires it, or to protect the rights and safety of users and the service.",
      ],
    },
    {
      heading: "Where your data is processed",
      paragraphs: [
        "Our main database and application servers are in Mumbai, India. Some providers listed above, such as sign-in, AI model providers, PostHog analytics, email delivery and Google, may process data in other countries. We choose providers that protect data in transit and limit what they receive to what the feature needs.",
      ],
    },
    {
      heading: "Job and founder data",
      paragraphs: [
        "Job listings come from public job feeds and employer career pages. Company and founder information comes from public sources and datasets. Emails shown for founders are not verified. If you are listed and want to be removed, email us and we will remove you.",
      ],
    },
    {
      heading: "Contacts you import",
      paragraphs: [
        "If you import a contacts file, such as your LinkedIn connections export, a Google Contacts or Outlook export, a vCard (.vcf) file or a CSV, the file is read in your browser and only the columns you choose are sent to us. Phone numbers, addresses and photos in those files are not read. For each contact we save their name, employer, job title, profile link and connection date as written in your file, and when you imported it. Email addresses, X handles and Instagram handles you map are held only while the import is being prepared and are deleted when it finishes, is cancelled, or expires after an hour; they are not saved. You can also add a contact yourself, and add private notes and tags (such as “college friend”) to any contact; these are saved as you write them. We also infer a job function and level from each job title to help you filter, and label that as our reading of the title.",
        "Only you can see your contacts, notes and tags. We use them only to show you who you know at an employer and to help you write a request that you send yourself. We never contact the people in your file, never show them to other users or match them across accounts, never use them to train AI models, and never send them to analytics. Referral steps you record on an application and the referral packet you prepare are private to you, and nothing is sent for you.",
        `Your contacts are kept until you delete them (one import, one contact, or everything, in the app), or until ${POLICY.networkRetentionDays} days pass without you signing in to Jingalala, when they are deleted automatically. Deleting your account deletes them too. Copies in our database backups are removed as those backups age out.`,
      ],
    },
    {
      heading: "Cookies and browser storage",
      paragraphs: [
        "We use your sign-in session and product preferences in browser storage. If you open a referral link, its code is kept in browser storage for up to 30 days, or until you sign in. When configured, PostHog is used for product analytics; analytics is on by default after the notice is shown, and you can turn it off at any time using Privacy settings in the footer or account menu. We do not use advertising cookies, autocapture, or session replay. PostHog receives page paths and defined product/API events, not form values or page contents.",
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
        "Access, correct or export your data: edit most of it in the app, download your Network contacts and referral steps as CSV files from the Network page, or email us for the rest.",
        "Delete your account or any Google connection at any time.",
        "Turn PostHog product analytics off or on in Privacy settings. For signed-in accounts, the preference is also saved to your account and applied to server-side product events.",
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
        `Jingalala is a paid digital service delivered online. It provides job search, resume tailoring, application tracking, an application inbox, founder contact lookup and related tools. A new account with a verified email gets ${n(WELCOME_CREDITS)} AI credits once and can use the app until they are spent or it buys a plan; after that you need an active Basic or Pro plan or a one-month payment. There is no free plan. The demo workspace is open to everyone and uses sample data only.`,
        "We do not apply to jobs for you and we do not send email unless you press Send. We are not an employer or recruiter and do not guarantee interviews, offers or any outcome.",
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
        `Basic costs ${usd(BASIC.monthly)} per month or ${usd(BASIC.yearly)} per year and adds ${n(BASIC.credits)} credits for each month of the plan. Pro costs ${usd(PRO.monthly)} per month or ${usd(PRO.yearly)} per year and adds ${n(PRO.credits)} credits for each month of the plan. A yearly payment adds twelve months of credits at once.`,
        `Intro offer: a new monthly subscriber can pay ${usd(BASIC.intro.amount)} (Basic) or ${usd(PRO.intro.amount)} (Pro) for the first ${BASIC.intro.days} days, with an introductory allowance of ${n(BASIC.intro.credits)} or ${n(PRO.intro.credits)} credits. After those ${BASIC.intro.days} days the plan renews automatically at the monthly price, and that month's credits are added when the payment is confirmed. The intro offer is for a customer's first subscription only. Cancel before the ${BASIC.intro.days} days end to avoid the full price.`,
        `Welcome credits: a new account with a verified email address gets ${n(WELCOME_CREDITS)} AI credits once, to try the product. They are given only once per email address, including after an account is deleted. While they last and before any purchase, you can use the app without a plan. They have no cash value, and this is a one-time starting balance, not a free plan.`,
        `Some actions cost credits (for example resume tailoring and founder unlock). The cost is shown before you spend it and is decided by our servers. Credits have no cash value, cannot be transferred or sold, and do not expire while your account is active.`,
        `Prices are in ${POLICY.currency}. Plans are billed in advance through ${partner}, ${POLICY.paymentPartnerRole}, and renew automatically every month or year until cancelled. Taxes are added at checkout where they apply. If a renewal payment fails, your plan may be paused until it succeeds.`,
        "We will tell you before a price change and it applies from your next renewal, not to a period you have already paid for.",
        `One month, no autopay: you can instead pay the monthly price of a plan (${usd(BASIC.monthly)} for Basic, ${usd(PRO.monthly)} for Pro) once. It gives ${ONE_TIME_DAYS} days of the plan and that month's credits, sets up no mandate or automatic payment, and does not renew. Buying another while one is running adds ${ONE_TIME_DAYS} more days. It has no intro offer. You cannot buy one while a subscription is active; if you subscribe while one is running, the subscription replaces it and the days left are not carried over.`,
        "All payments are final and non-refundable, as set out in the Refund & Cancellation Policy, which is part of these terms. You must confirm that you have read it at checkout.",
        "Credits are restored automatically when a paid task fails or produces nothing. This restores credits; it is not a refund of money.",
        "You can cancel at any time to stop future charges. Cancelling does not refund anything already paid.",
      ],
    },
    {
      heading: "Acceptable use",
      items: [
        "Do not scrape, resell or bulk-export our data, probe or disrupt the service, bypass credits or limits, or use it to break the law or others' rights.",
        "Import only contacts you are entitled to keep, such as your own connections. Do not import purchased, scraped or other third-party contact lists.",
        "Founder and contact details, including emails, may be unverified or incomplete. Use them respectfully, for individual and relevant messages, and in line with the anti-spam and privacy laws that apply to you.",
        "Sending is capped per day and may be limited or stopped if it looks abusive. We may suspend or end accounts that break these terms, and no payment is refunded when we do.",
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
        "To the extent the law allows, Jingalala is not liable for indirect or consequential loss, lost opportunities or lost data, and our total liability for any claim is limited to what you paid us in the 12 months before it. Nothing here limits liability that cannot be limited by law, or any right you have under the law where you live that cannot be waived by agreement.",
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
        `You can stop using Jingalala, cancel your plan and delete your account at any time. Cancelling or deleting your account does not entitle you to a refund. Questions or notices: ${SUPPORT_EMAIL}.`,
      ],
    },
  ],
};

export const REFUND = {
  title: "Refund & Cancellation Policy",
  updated: UPDATED,
  intro:
    "Jingalala is a paid digital service. All payments are final and non-refundable. We do not give refunds or money back after any payment, including the intro-week payment, monthly and yearly renewals, unused time and unused credits, whatever the reason. You can cancel at any time to stop future charges.",
  highlights: [
    ["No refunds", "Every payment is final, whether or not you used the service."],
    ["Cancel any time", "Cancelling stops future charges. It does not refund anything you have already paid."],
    ["Check before you pay", "Open the demo workspace first (sample data, no sign-up). At checkout you confirm that you have read this policy."],
    ["Billing errors", `A charge made in error, such as the same period billed twice, is reversed. Write to us and we reply ${POLICY.supportResponse}.`],
  ],
  sections: [
    {
      heading: "No refunds",
      paragraphs: ["All fees are non-refundable once paid. We do not refund, credit back or otherwise return money for:"],
      items: [
        "The intro-week payment, whether or not you cancel afterwards.",
        "Monthly renewals and yearly plans, including a renewal you forgot to cancel before it was charged.",
        "A one-month payment, including any days left on it when you subscribe.",
        "The unused part of a billing period, including after you cancel or delete your account.",
        "Unused credits. Credits have no cash value.",
        "Change of mind, not using the service, or not needing it any more.",
        "Not getting interviews, offers or replies, or disagreeing with the content of an AI-generated result. We do not guarantee outcomes.",
        "An account suspended or closed for breaking the Terms of Service.",
      ],
    },
    {
      heading: "Before you pay",
      items: [
        "Try the demo workspace first. It uses sample data and needs no sign-up.",
        "The pricing cards, this page and the checkout page show the price, how often you are billed, and that payments are final.",
        "At checkout you must tick a box confirming that you have read this policy and understand that your payment is non-refundable. The version of the policy you accepted is recorded with the payment.",
        `Intro offer: you pay ${usd(BASIC.intro.amount)} (Basic) or ${usd(PRO.intro.amount)} (Pro) today and the plan renews at the full monthly price after ${BASIC.intro.days} days. The intro payment is final. To avoid the full price, cancel before the ${BASIC.intro.days} days end.`,
      ],
    },
    {
      heading: "How to cancel",
      items: [
        `Yourself, any time: open the ${partner} customer portal at ${POLICY.customerPortalUrl}, sign in with the email you paid with, open Subscriptions and choose Cancel. You can cancel at the next billing date, so the plan stays active until the period you paid for ends, or cancel immediately, so it ends at once and the unused time is not refunded.`,
        `By email: write to ${SUPPORT_EMAIL} from your Jingalala account email with the subject "Cancel subscription". We cancel it at your next billing date within ${POLICY.cancelByEmailBusinessDays} business days and confirm by email. Send it at least ${POLICY.cancelByEmailBusinessDays} business days before your renewal date to be sure it takes effect first.`,
        "To avoid the next charge, cancel before your renewal date. Deleting your Jingalala account does not by itself stop a subscription; cancel it first.",
      ],
    },
    {
      heading: "What happens when you cancel",
      items: [
        "You will not be charged again.",
        "Your plan ends when the period you paid for ends, or at once if you cancel immediately. Nothing already paid is refunded.",
        "After your plan ends the app is locked until you subscribe again. Your profile, applications and resumes are kept, and your remaining credits stay in your balance. You can delete your account and data at any time.",
      ],
    },
    {
      heading: "Billing errors and your legal rights",
      items: [
        `A charge made in error is not a purchase, so the no-refund rule does not cover it. Examples: the same period charged twice, an amount different from the price shown at checkout, or a charge after a cancellation that took effect before the renewal. Tell us; we reply ${POLICY.supportResponse} and reverse confirmed errors within ${POLICY.billingErrorBusinessDays} business days.`,
        `If you paid and your plan did not activate, and we cannot fix it within ${POLICY.deliveryFixBusinessDays} business days of you telling us, we return that payment, because we did not provide what you paid for.`,
        "Nothing in this policy limits a right you have under the law where you live that cannot be waived by agreement.",
        `Money returned under this section goes back to the card or method used for the payment, through ${partner}, including any tax charged on it. It usually reaches you in ${POLICY.payoutBusinessDays} business days, depending on your bank. If your bank converted currency, the amount can differ slightly.`,
      ],
    },
    {
      heading: "Credits",
      paragraphs: [
        "When a paid task fails, times out or produces nothing, the credits it cost are returned to your balance automatically. This restores credits; it is not a refund of money, and credits have no cash value.",
      ],
    },
    {
      heading: "Disputes and chargebacks",
      paragraphs: [
        "If you think a charge is wrong, please write to us first; we fix confirmed errors quickly, usually faster than a bank dispute. If a chargeback is filed for a payment that is final under this policy, we may pause the account while it is looked into, and we will give the payment provider this policy, the version you accepted at checkout and the records needed to respond.",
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
    ["Basic and Pro", "Active in your account shortly after your payment is confirmed."],
    ["Intro week", `${n(BASIC.intro.credits)} credits (Basic) or ${n(PRO.intro.credits)} (Pro) for the first ${BASIC.intro.days} days, then the full monthly credits.`],
    ["Access", "In your browser at jingalala.work. No download or installation."],
    ["Problem?", `Tell us and we will fix it within ${POLICY.deliveryFixBusinessDays} business days. If we cannot, we return that payment.`],
  ],
  sections: [
    {
      heading: "What you receive",
      items: [
        `Basic: ${n(BASIC.credits)} credits for every month you have paid for, the job board with match scores, the application board, your personal Jingalala inbox address for replies, the resume studio with ATS pointers, founder profiles and email drafts, and the portfolio builder.`,
        `Pro: everything in Basic, with ${n(PRO.credits)} credits for every month you have paid for. A yearly payment adds twelve months of credits at once (${n(BASIC.credits * 12)} for Basic, ${n(PRO.credits * 12)} for Pro).`,
        "A payment receipt by email from our payment partner.",
      ],
    },
    {
      heading: "When you receive it",
      items: [
        "Your plan and credits are applied automatically when our payment partner confirms your payment. This is usually within a few minutes.",
        `If you take the intro offer, the first ${BASIC.intro.days} days include an introductory allowance of credits. The full monthly credits are added when the first full-price payment is confirmed. Each later monthly renewal adds that month's credits when the renewal payment is confirmed.`,
        `A one-month payment gives access for ${ONE_TIME_DAYS} days from the moment it is confirmed (or from the end of a month you already have) and adds that month's credits at once. Nothing renews.`,
        "Open the app and refresh the page if your plan is not showing yet.",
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
        `If your plan or its credits have not appeared after 30 minutes, email ${SUPPORT_EMAIL} with the email you paid with and your receipt. We will fix it. If we cannot fix it within ${POLICY.deliveryFixBusinessDays} business days, we return that payment, as described in the Refund & Cancellation Policy.`,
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
