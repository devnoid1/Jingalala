import React, { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import ProductShot from "./ProductShot.jsx";
import { CREDIT_COSTS } from "../data/plans.js";

const cost = (id) => CREDIT_COSTS.find((c) => c.id === id).credits;

/**
 * The job search as one path: discover, prepare, apply, track, connect, present. Each stage is a real screen of the demo
 * workspace (unedited captures in public/assets/product, sample data) with what that screen does in plain words. Every
 * sentence is something the product does; credit costs come from CREDIT_COSTS, and nothing is described as automatic.
 *
 * Tabs with the arrow-key pattern. Without JavaScript the tab strip is hidden and all six panels show, stacked
 * (styles/public.css), so the page reads the same to a crawler as to a visitor.
 */
const STAGES = [
  {
    id: "discover", name: "Discover",
    body: "Browse roles from public job feeds and employer career pages. Each one is scored against the profile you save, and you can filter by work mode, country, skills and salary.",
    demo: ["Open Jobs", "/demo/jobs"],
    img: ["jobs-filters", [1208, 790], [720, 1280], "The job board in the demo workspace with the Filters panel open: work mode, employment type, country, skills, years of experience and minimum salary."],
  },
  {
    id: "prepare", name: "Prepare",
    body: `Add your resume once and see how it reads against one posting: an estimate, the keywords it has and the ones it lacks. Then get stronger versions of your own lines. Nothing is invented and your format stays. Line-by-line pointers cost ${cost("resume_review")} credits and a tailored resume ${cost("resume_tailor")}, shown before you spend them.`,
    demo: ["Open Resume", "/demo/resume"],
    img: ["resume", [1208, 790], [720, 1200], "The resume screen for one job in the demo workspace: an ATS match estimate with scores for keywords, role title, numbers, action verbs and ease of skimming, then the keywords from the posting that are in the resume and the ones that are not."],
  },
  {
    id: "apply", name: "Apply",
    body: "Open a role to see why it matches and what it asks for. You apply on the employer’s own page. Mark the role as applied and it becomes a card on your board. Jingalala never applies for you.",
    demo: ["Open a job", "/demo/jobs?job=job_1"],
    img: ["job-detail", [1208, 790], [720, 1200], "A job open in the demo workspace, with its match score, why it matches, the skills you share and how each fit signal was scored."],
  },
  {
    id: "track", name: "Track",
    body: "Applied, Interview, Offer, Rejected and Ghosted (moved automatically after 30 days of silence). Add notes, interview dates and offer details to each card.",
    demo: ["Open Applications", "/demo/applications"],
    img: ["applications", [1208, 790], [720, 1200], "The application board in the demo workspace: cards in Applied, Interview, Offer and Rejected stages, each with the latest email from the company."],
  },
  {
    id: "connect", name: "Connect",
    body: `You get your own Jingalala inbox address; when a company replies to it, the matching card moves forward. Founder profiles come from public sources, contact details show for ${cost("founder_unlock")} credits, and you write and send your own email.`,
    demo: ["Open Founders", "/demo/founders"],
    img: ["founders", [1208, 790], [720, 1280], "The founders page in the demo workspace: company cards with founders listed, a Hiring tag and a Show contacts button priced in credits."],
  },
  {
    id: "present", name: "Present",
    body: "Build a portfolio from your own resume and projects, review the draft, and publish it when you are ready. It lives at its own public address that you can share.",
    demo: ["Open Portfolio", "/demo/portfolio"],
    img: ["portfolio", [956, 646], [632, 1280], "A portfolio page built in the demo workspace: the owner’s name set large, with their title and a short introduction."],
  },
];

export default function HowItWorks() {
  const [active, setActive] = useState(0);
  const tabs = useRef([]);

  const onKeyDown = (e, i) => {
    const last = STAGES.length - 1;
    const next = { ArrowRight: i === last ? 0 : i + 1, ArrowLeft: i === 0 ? last : i - 1, Home: 0, End: last }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    setActive(next);
    tabs.current[next]?.focus();
  };

  return (
    <Section id="how-it-works" fullWidth className="band band-white">
      <div className="wrap">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:gap-14 items-end">
          <h2 className="lg:col-span-7 font-display text-section-h2 text-ink">
            From the first search to a published portfolio.
          </h2>
          <p className="lg:col-span-5 text-body-lg leading-relaxed text-ink-2">
            One path through the whole job search. Each step below is a real screen you can open in the demo workspace, with sample data and no sign-up.
          </p>
        </div>

        <div className="mt-10 lg:mt-14">
          <div role="tablist" aria-label="Stages of a job search" className="tour-tabs">
            {STAGES.map((s, i) => (
              <button
                key={s.id} ref={(el) => (tabs.current[i] = el)} type="button" role="tab"
                id={`tour-tab-${s.id}`} aria-controls={`tour-panel-${s.id}`}
                aria-selected={i === active} tabIndex={i === active ? 0 : -1}
                onClick={(e) => { setActive(i); e.currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" }); }} onKeyDown={(e) => onKeyDown(e, i)} className="tour-tab"
              >
                <span>{String(i + 1).padStart(2, "0")}</span>{s.name}
              </button>
            ))}
          </div>

          <div className="tour-panels mt-8 lg:mt-10">
            {STAGES.map((s, i) => (
              <div key={s.id} id={`tour-panel-${s.id}`} role="tabpanel" aria-labelledby={`tour-tab-${s.id}`} data-active={i === active} className="tour-panel">
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-x-12 gap-y-4 items-start">
                  <h3 className="lg:col-span-3 font-display text-card-h3 text-ink">{s.name}</h3>
                  <p className="lg:col-span-6 text-body-lg leading-relaxed text-ink-2">{s.body}</p>
                  <div className="lg:col-span-3 lg:justify-self-end">
                    <Link to={s.demo[1]} className="btn btn-ghost whitespace-nowrap">{s.demo[0]} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
                  </div>
                </div>
                {/* Quiet stage: the lime stage is reserved for the hero and the closing call to action, so it stays a moment instead of a pattern. */}
                <div className="stage stage-quiet tour-stage mt-8">
                  <figure className="shot w-full">
                    <div className="shot-crop">
                      <ProductShot name={s.img[0]} size={s.img[1]} phone={s.img[2]} alt={s.img[3]} eager={i === 0} />
                    </div>
                    <figcaption>Demo workspace, sample data.</figcaption>
                  </figure>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </Section>
  );
}
