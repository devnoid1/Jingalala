/**
 * Centralized Site Content & Copy for Jingalala
 * Adheres to Aarivi information architecture and section requirements.
 *
 * Every claim here must be true of the shipped product (payment providers compare what a site says with what it
 * delivers). No invented customers, logos, review quotes or counts; sample UI is labelled as sample data.
 * Plans and prices live in data/plans.js; who operates the service and the policy numbers live in data/business.js.
 * There is no free plan and no refunds: do not add copy that implies either.
 */
import { PLANS, CREDIT_COSTS } from "./plans.js";
import { SUPPORT_EMAIL, POLICY, BRAND } from "./business.js";

export { SUPPORT_EMAIL };

const BASIC = PLANS.find((p) => p.id === "basic");
const PRO = PLANS.find((p) => p.id === "pro");
const cost = (id) => CREDIT_COSTS.find((c) => c.id === id).credits;
const n = (v) => v.toLocaleString("en-US");

export const SITE_CONTENT = {
  brand: {
    name: BRAND,
    tagline: "Job Search & Application Management",
    navCta: "Get Started",
    navSignIn: "Sign In",
  },

  hero: {
    eyebrow: "YOUR JOB SEARCH, ALL IN ONE PLACE",
    headline: "Your job search, all in one place.",
    subheadline: "Discover opportunities. Track applications. Move your career forward.",
    description:
      "Find relevant opportunities, organize every application, and manage your job search from one focused workspace.",
    primaryCta: {
      label: "Get Started",
      href: "/signup",
    },
    secondaryCta: {
      label: "Watch Demo",
      href: "/demo/resume",
    },
    // Illustrative demo application records for the dashboard preview (fictional companies, labelled as sample data).
    demoApplications: [
      {
        id: "app-1",
        title: "Frontend Developer",
        company: "Acme Corp",
        companyInitials: "AC",
        companyBg: "#1E293B",
        location: "San Francisco, CA (Remote)",
        type: "Full-time",
        status: "Interview",
        statusVariant: "warning", // status warning color #D99A22
        appliedDate: "Oct 24",
        matchScore: "96%",
      },
      {
        id: "app-2",
        title: "Product Designer",
        company: "Northwind Labs",
        companyInitials: "NL",
        companyBg: "#4F46E5",
        location: "New York, NY (Remote)",
        type: "Full-time",
        status: "Offer",
        statusVariant: "success", // status success color #238636
        appliedDate: "Oct 21",
        matchScore: "94%",
      },
      {
        id: "app-3",
        title: "Full Stack Developer",
        company: "Example Labs",
        companyInitials: "EL",
        companyBg: "#0F766E",
        location: "Austin, TX (Hybrid)",
        type: "Full-time",
        status: "Applied",
        statusVariant: "info",
        appliedDate: "Oct 28",
        matchScore: "89%",
      },
      {
        id: "app-4",
        title: "UI/UX Designer",
        company: "Studio North",
        companyInitials: "SN",
        companyBg: "#C026D3",
        location: "London, UK (Remote)",
        type: "Contract",
        status: "Review",
        statusVariant: "neutral",
        appliedDate: "Oct 29",
        matchScore: "92%",
      },
      {
        id: "app-5",
        title: "Data Analyst",
        company: "Example Analytics",
        companyInitials: "EA",
        companyBg: "#EA580C",
        location: "Chicago, IL (On-site)",
        type: "Full-time",
        status: "Applied",
        statusVariant: "info",
        appliedDate: "Oct 27",
        matchScore: "86%",
      },
    ],
    // Plain facts about how the product behaves (each is enforced in code), shown instead of a logo strip.
    trustPoints: [
      "Try the full demo workspace first. No sign-up needed.",
      "You approve every email. Nothing is sent automatically.",
      "Delete your account and data any time.",
    ],
  },

  categories: {
    eyebrow: "EXPLORE OPPORTUNITIES",
    heading: "Find every kind of role in one place.",
    description:
      "Discover opportunities across different industries, experience levels, and career paths.",
    chips: [
      { id: "ai", label: "AI Engineer", icon: "Bot" },
      { id: "frontend", label: "Frontend Developer", icon: "Code" },
      { id: "backend", label: "Backend Developer", icon: "Server" },
      { id: "fullstack", label: "Full Stack Developer", icon: "Layers" },
      { id: "product-designer", label: "Product Designer", icon: "Layout" },
      { id: "ui-ux", label: "UI/UX Designer", icon: "Layout" },
      { id: "data-analyst", label: "Data Analyst", icon: "BarChart3" },
      { id: "data-scientist", label: "Data Scientist", icon: "Binary" },
      { id: "devops", label: "DevOps Engineer", icon: "Cpu" },
      { id: "mobile", label: "Mobile Developer", icon: "Smartphone" },
      { id: "marketing", label: "Marketing", icon: "Megaphone" },
      { id: "qa", label: "QA Engineer", icon: "CheckSquare" },
      { id: "internships", label: "Internships", icon: "GraduationCap" },
      { id: "remote", label: "Remote Jobs", icon: "Globe" },
    ],
  },

  howItWorks: {
    eyebrow: "HOW IT WORKS",
    heading: "Find opportunities, stay organized, and get hired.",
    description: "One focused workspace for the important parts of your job search.",
    steps: [
      {
        id: "search",
        num: "01",
        label: "SEARCH",
        title: "Find relevant opportunities.",
        description:
          "Explore opportunities that align with your skills, interests, and career goals with clear filters.",
      },
      {
        id: "track",
        num: "02",
        label: "TRACK",
        title: "Manage every application.",
        description:
          "Keep track of applications, interviews, notes, and your progress in one organized workspace.",
      },
      {
        id: "prepare",
        num: "03",
        label: "PREPARE",
        title: "Get your applications ready.",
        description:
          "Keep your resume, profile, and application materials organized so you can apply with confidence.",
      },
      {
        id: "organize",
        num: "04",
        label: "STAY ORGANIZED",
        title: "Keep your job search moving.",
        description:
          "Replies land in your Jingalala inbox and move your cards forward, so you always see where each application stands.",
      },
    ],
  },

  everythingYouNeed: {
    eyebrow: "ALSO INCLUDED",
    heading: "Everything you need to find opportunities and get hired.",
    description: "Bring your job search essentials together in one simple workspace.",
    cards: [
      {
        id: "card-1",
        eyebrow: "APPLICATION TRACKING",
        title: "Never lose track of an application.",
        description:
          "Organize the companies you've applied to and monitor each application's progress from submission to offer.",
        badge: "Status Pipeline",
      },
      {
        id: "card-2",
        eyebrow: "SMART JOB DISCOVERY",
        title: "Find roles that match your goals.",
        description:
          "Explore opportunities using relevant search filters, remote preferences, and curated job categories.",
        badge: "Keyword Filters",
      },
      {
        id: "card-3",
        eyebrow: "RESUME MANAGEMENT",
        title: "Get your resume ready.",
        description:
          "Keep your career profile and tailored application materials organized so you are always interview-ready.",
        badge: "Profile Kit",
      },
      {
        id: "card-4",
        eyebrow: "NEXT STEPS",
        title: "Stay ready for what's next.",
        description:
          "Keep interview dates, notes, and next steps visible throughout your job search.",
        badge: "Milestones",
      },
    ],
  },

  faq: {
    eyebrow: "FAQ",
    heading: "Frequently asked questions.",
    description: "Everything you need to know about using Jingalala.",
    items: [
      {
        q: "What is Jingalala?",
        a: "Jingalala is a job-search workspace. It lists jobs from public job feeds and employer career pages, scores how well each one matches your profile, tailors your resume to a specific job, tracks your applications on a board, and gives you an inbox address so recruiter replies move your cards for you.",
      },
      {
        q: "Does Jingalala apply to jobs for me?",
        a: "No. You decide where to apply. Jingalala never applies on your behalf and never sends an email unless you press Send. We do not guarantee interviews or offers.",
      },
      {
        q: "How much does Jingalala cost?",
        a: `Basic is $${BASIC.monthly} per month or $${BASIC.yearly} per year with ${n(BASIC.credits)} credits a month. Pro is $${PRO.monthly} per month or $${PRO.yearly} per year with ${n(PRO.credits)} credits a month. Prices are in ${POLICY.currency}, taxes are added at checkout, and payments are handled by ${POLICY.paymentPartner}. Plans renew automatically until you cancel.`,
        link: { to: "/pricing", label: "See full pricing" },
      },
      {
        q: "What is the intro week?",
        a: `A new monthly subscriber pays $${BASIC.intro.amount} (Basic) or $${PRO.intro.amount} (Pro) for the first ${BASIC.intro.days} days. After that the plan renews at $${BASIC.monthly} or $${PRO.monthly} a month unless you cancel before the ${BASIC.intro.days} days end. The intro payment is final and non-refundable.`,
      },
      {
        q: "Can I try Jingalala before paying?",
        a: `Yes, in two ways. Open the demo workspace (sample data, no sign-up) to see how it works. Or take the intro week and use the full product for $${BASIC.intro.amount} (Basic) or $${PRO.intro.amount} (Pro) before the plan renews. Jingalala has no free plan.`,
        link: { to: "/demo/resume", label: "Open the demo workspace" },
      },
      {
        q: "What are credits?",
        a: `Credits pay for AI actions. For example, tailoring your resume to one job costs ${cost("resume_tailor")} credits and unlocking a company's founder details costs ${cost("founder_unlock")}. The cost is shown before you spend it, and credits are restored automatically if a task fails.`,
        link: { to: "/pricing#credits", label: "See what each action costs" },
      },
      {
        q: "What do I get after I pay?",
        a: "Your plan is switched on in your account shortly after your payment is confirmed, usually within a few minutes, and your credits are added. You get a receipt by email. Nothing is shipped; everything is used online.",
        link: { to: "/delivery", label: "Read the Delivery Policy" },
      },
      {
        q: "Can I get a refund?",
        a: "No. All payments are final and non-refundable, including the intro week, renewals and yearly plans. You confirm this at checkout. Charges made in error, such as the same period billed twice, are reversed, and rights you have under the law where you live are not affected.",
        link: { to: "/refund", label: "Read the Refund & Cancellation Policy" },
      },
      {
        q: "How do I cancel?",
        a: "You can cancel any time, and you will not be charged again. Cancel in the payment customer portal, or email us. Cancelling stops future charges; it does not refund what you have already paid. Deleting your account does not cancel a subscription, so cancel first.",
        link: { to: "/refund#how-to-cancel", label: "How to cancel" },
      },
      {
        q: "Can I track multiple job applications?",
        a: "Yes. Each application sits on a board in one of five stages: Applied, Interview, Offer, Rejected or Ghosted (moved automatically after 30 days of silence). You can add notes, interview dates and offer details.",
      },
      {
        q: "How can I find suitable opportunities?",
        a: "Filter the job board by work mode, job type, country, skills and salary, and sort by how well each role matches the profile you save. Role categories such as internships and remote jobs are one click away.",
      },
      {
        q: "Is my Gmail data safe?",
        a: "Connecting Gmail is optional. Sending needs only permission to send mail you wrote, and only when you click Send. Reading replies is a separate connection that stores only messages matching your own applications. You can disconnect any time. We do not use Google user data for advertising or to train AI models.",
        link: { to: "/privacy", label: "Read the Privacy Policy" },
      },
      {
        q: "Where does the job and founder data come from?",
        a: "Jobs come from public job feeds and employer career pages. Founder details come from public sources and datasets, and emails shown are not verified. If you are listed and want to be removed, email us and we will remove you.",
      },
      {
        q: "How can I contact support?",
        a: `Email ${SUPPORT_EMAIL} or use the contact form. We reply ${POLICY.supportResponse}.`,
        link: { to: "/support", label: "Visit Customer Support" },
      },
    ],
  },

  finalCta: {
    heading: "Ready to start applying?",
    description:
      "Bring your job search into one place and take the next step in your career.",
    buttonLabel: "Get Started",
    buttonHref: "/signup",
  },

  footer: {
    description:
      "A simpler way to discover opportunities, track applications, and manage your job search.",
    linkGroups: [
      {
        title: "PRODUCT",
        links: [
          { label: "Features", href: "/#how-it-works" },
          { label: "Job Categories", href: "/#categories" },
          { label: "Pricing", href: "/pricing" },
          { label: "Demo Workspace", href: "/demo/resume" },
        ],
      },
      {
        title: "COMPANY",
        links: [
          { label: "About", href: "/about" },
          { label: "Contact", href: "/contact" },
          { label: "Support", href: "/support" },
        ],
      },
      {
        title: "LEGAL",
        links: [
          { label: "Terms of Service", href: "/terms" },
          { label: "Privacy Policy", href: "/privacy" },
          { label: "Refund & Cancellation", href: "/refund" },
          { label: "Delivery Policy", href: "/delivery" },
        ],
      },
      {
        title: "ACCOUNT",
        links: [
          { label: "Sign In", href: "/signin" },
          { label: "Get Started", href: "/signup" },
        ],
      },
    ],
  },
};
