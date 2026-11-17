/**
 * Per-page metadata for the pre-rendered public pages (scripts/prerender.mjs writes one static HTML file per entry,
 * with its own <title>, description and canonical URL, and builds sitemap.xml from this list) and for the live
 * document.title when a visitor navigates client-side. Plain ESM: loaded directly by Node scripts.
 */
import { PLANS } from "./plans.js";

const pro = PLANS.find((p) => p.id === "pro");

export const HOME_TITLE = "Jingalala - Job Search & Application Management";

export const PAGES = [
  {
    path: "/",
    title: HOME_TITLE,
    description:
      "Find jobs, tailor your resume to each one, track every application and keep replies in one inbox. Free to start; Pro is $" +
      `${pro.monthly}/month or $${pro.yearly}/year.`,
  },
  {
    path: "/about",
    title: "About Jingalala",
    description:
      "What Jingalala is, what it does and does not do, and who operates it. A job-search workspace for finding roles, tailoring resumes and tracking applications.",
  },
  {
    path: "/pricing",
    title: "Pricing",
    description:
      `Jingalala is free to start with 50 credits. Pro is $${pro.monthly} per month or $${pro.yearly} per year with ${pro.credits.toLocaleString("en-US")} credits a month. ` +
      "See exactly what you receive after payment, how credits work, and how to cancel.",
  },
  {
    path: "/contact",
    title: "Contact Us",
    description: "Email, phone, postal address and support hours for Jingalala, plus how quickly we reply and how to escalate a complaint.",
  },
  {
    path: "/support",
    title: "Customer Support",
    description: "Get help with Jingalala: billing, cancellation, refunds, your account, Gmail connections and data requests, with response times.",
  },
  {
    path: "/terms",
    title: "Terms of Service",
    description: "The terms for using Jingalala: your account, plans and credits, customer obligations, service limitations and liability.",
  },
  {
    path: "/privacy",
    title: "Privacy Policy",
    description: "What data Jingalala collects, how Gmail and other Google user data is handled, who we share it with, and your choices.",
  },
  {
    path: "/refund",
    title: "Refund & Cancellation Policy",
    description: "How to cancel a Jingalala subscription, who is eligible for a refund, how to ask for one, and how long it takes.",
  },
  {
    path: "/delivery",
    title: "Delivery Policy",
    description: "Jingalala is a digital service. What you receive after signing up or paying, how quickly, and what to do if it does not arrive.",
  },
];

export const metaFor = (path) => PAGES.find((p) => p.path === path);

export const fullTitle = (page) => (page.path === "/" ? page.title : `${page.title} | Jingalala`);
