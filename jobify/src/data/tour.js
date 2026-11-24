/**
 * The job search as one path: discover, prepare, apply, track, connect, present. Each stage is a real screen of the demo
 * workspace (unedited captures in public/assets/product, sample data) with what that screen does in plain words.
 *
 * Shared by the product chapters (components/Chapters.jsx) and the numbered path (components/HowItWorks.jsx), so the two
 * can never disagree. Every sentence is something the product does; credit costs come from CREDIT_COSTS, and nothing is
 * described as automatic. `body` is the wording that was reviewed with the payment gateways: change it only when the
 * product changes. `title` and `short` are headings and one-line summaries of the same facts.
 */
import { CREDIT_COSTS } from "./plans.js";

const cost = (id) => CREDIT_COSTS.find((c) => c.id === id).credits;

export const STAGES = [
  {
    id: "discover", name: "Discover",
    title: "Find roles that fit your profile.",
    short: "See open roles, each with a match score against the profile you save.",
    short: "Browse roles and see how well each one matches the profile you save.",
    body: "Browse roles from public job feeds and employer career pages. Each one is scored against the profile you save, and you can filter by work mode, country, skills and salary.",
    demo: ["Open Jobs", "/demo/jobs"],
    img: ["jobs-filters", [1208, 790], [720, 1280], "The job board in the demo workspace with the Filters panel open: work mode, employment type, country, skills, years of experience and minimum salary."],
  },
  {
    id: "prepare", name: "Prepare",
    title: "Read your resume the way a posting does.",
    short: "Check how your resume reads against one job, then improve your own lines.",
    short: "Add your resume once and see how it reads against one job.",
    body: `Add your resume once and see how it reads against one posting: an estimate, the keywords it has and the ones it lacks. Then get stronger versions of your own lines. Nothing is invented and your format stays. Line-by-line pointers cost ${cost("resume_review")} credits and a tailored resume ${cost("resume_tailor")}, shown before you spend them.`,
    // Interview prep is a shipped screen (Career > Interview prep); the costs are the ones on /pricing.
    extra: `Interview prep is here too: a prep pack for one job costs ${cost("interview_prep")} credits and a scored practice answer ${cost("interview_answer")}, also shown before you spend them.`,
    demo: ["Open Resume", "/demo/resume"],
    demo2: ["Open Interview prep", "/demo/interview"],
    img: ["resume", [1208, 790], [720, 1280], "The resume screen for one job in the demo workspace: an ATS match estimate with scores for keywords, role title, numbers, action verbs and ease of skimming, then the keywords from the posting that are in the resume and the ones that are not."],
  },
  {
    id: "apply", name: "Apply",
    title: "Know why a role matches.",
    short: "Apply on the employer’s own page, then mark the role as applied.",
    body: "Open a role to see why it matches and what it asks for. You apply on the employer’s own page. Mark the role as applied and it becomes a card on your board. Jingalala never applies for you.",
    demo: ["Open a job", "/demo/jobs?job=job_1"],
    img: ["job-detail", [1208, 790], [720, 1280], "A job open in the demo workspace, with its match score, why it matches, the skills you share and how each fit signal was scored."],
  },
  {
    id: "track", name: "Track",
    title: "Every application on one board.",
    short: "Move each application through five stages and keep notes on its card.",
    short: "Five stages, with notes, interview dates and offer details on each card.",
    body: "Applied, Interview, Offer, Rejected and Ghosted (moved automatically after 30 days of silence). Add notes, interview dates and offer details to each card.",
    demo: ["Open Applications", "/demo/applications"],
    img: ["applications", [1208, 790], [720, 1280], "The application board in the demo workspace: cards in Applied, Interview, Offer and Rejected stages, each with the latest email from the company."],
  },
  {
    id: "connect", name: "Connect",
    title: "Replies that move your cards.",
    short: "Replies to your Jingalala inbox move your cards. You write and send your own email.",
    short: "Your own inbox address moves cards forward. You write and send your own email.",
    body: `You get your own Jingalala inbox address; when a company replies to it, the matching card moves forward. Founder profiles come from public sources, contact details show for ${cost("founder_unlock")} credits, and you write and send your own email.`,
    demo: ["Open Founders", "/demo/founders"],
    img: ["founders", [1208, 790], [720, 1280], "The founders page in the demo workspace: company cards with founders listed, a Hiring tag and a Show contacts button priced in credits."],
  },
  {
    id: "present", name: "Present",
    title: "A portfolio you publish yourself.",
    short: "Turn your resume and projects into a page of your own. It goes live only when you publish it.",
    short: "Built from your own resume and projects. Published only when you say so.",
    body: "Build a portfolio from your own resume and projects, review the draft, and publish it when you are ready. It lives at its own public address that you can share.",
    demo: ["Open Portfolio", "/demo/portfolio"],
    img: ["portfolio", [956, 646], [632, 1280], "A portfolio page built in the demo workspace: the owner’s name set large, with their title and a short introduction."],
  },
];

/**
 * One line per screen of the workspace, each opening that screen in the no-sign-up demo. Only things the product does.
 */
export const WORKSPACE_PARTS = [
  ["Job board", "/demo/jobs"],
  ["Match scores", "/demo/jobs?job=job_1"],
  ["Filters", "/demo/jobs"],
  ["Resume keywords", "/demo/resume"],
  ["Tailored resume", "/demo/resume"],
  ["Interview prep", "/demo/interview"],
  ["Application board", "/demo/applications"],
  ["Jingalala inbox", "/demo/applications"],
  ["Founder profiles", "/demo/founders"],
  ["Email drafts", "/demo/founders"],
  ["Portfolio", "/demo/portfolio"],
];
