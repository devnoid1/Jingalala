import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import Photo from "./Photo.jsx";

/**
 * "Who it's for": three audiences, each with a product-context photo and a link into the matching part of the no-sign-up
 * demo workspace (so the click shows the product instead of promising it). Copy describes what the product does for that
 * search; it makes no claims about results and shows no stock person as a customer.
 */
const AUDIENCES = [
  {
    photo: "students-library",
    title: "Students and new graduates",
    body: "Track every internship and entry-level application on one board, and keep each recruiter reply in your Jingalala inbox.",
    to: "/demo/applications",
    cta: "See the application board",
    position: "center 40%",
  },
  {
    photo: "desk-planner",
    title: "Career changers",
    body: "Keep one profile and tailor a resume to each new direction, with every line checked against your own experience.",
    to: "/demo/resume",
    cta: "Try resume tailoring",
    position: "center 55%",
  },
  {
    photo: "desk-notebook",
    title: "Remote and hybrid seekers",
    body: "Filter jobs by work mode and country, then see how well each role matches the profile you save.",
    to: "/demo/jobs",
    cta: "Browse jobs in the demo",
    position: "center 60%",
  },
];

export default function Audiences() {
  return (
    <Section id="who-its-for" className="py-16 md:py-24 bg-cream border-t border-line-soft">
      <div className="mx-auto max-w-[820px] text-center">
        <div className="tag-chip tag-sky mb-4"><span>Who it&apos;s for</span></div>
        <Reveal>
          <h2 className="font-display text-section-h2 text-ink">Built for how you search.</h2>
          <p className="mt-3.5 mx-auto max-w-[520px] font-body text-[15px] sm:text-[16px] text-muted leading-relaxed">
            Whether you are applying for a first role, changing direction or searching from anywhere, the workspace works the same way.
          </p>
        </Reveal>
      </div>

      <ul className="mt-12 md:mt-14 mx-auto max-w-[1120px] grid grid-cols-1 md:grid-cols-3 gap-4 md:gap-5">
        {AUDIENCES.map((a) => (
          <li key={a.title} className="group">
            <Link
              to={a.to}
              className="flex h-full flex-col rounded-[22px] bg-white border border-line p-3 shadow-subtle transition-shadow duration-200 hover:shadow-card-hover"
            >
              <Photo
                name={a.photo}
                position={a.position}
                sizes="(min-width: 1120px) 360px, (min-width: 768px) 30vw, 92vw"
                className="aspect-[4/3] rounded-[14px]"
                imgClassName="motion-safe:transition-transform motion-safe:duration-500 motion-safe:group-hover:scale-[1.03]"
              />
              <div className="flex flex-1 flex-col px-2 pb-3 pt-5">
                <h3 className="font-display text-card-h3 text-ink">{a.title}</h3>
                <p className="mt-2 font-body text-[14.5px] leading-relaxed text-muted">{a.body}</p>
                <span className="mt-auto inline-flex items-center gap-1.5 pt-5 font-body text-[14px] font-medium text-brand-800 group-hover:underline underline-offset-4">
                  {a.cta} <ArrowRight className="h-4 w-4 transition-transform motion-safe:group-hover:translate-x-0.5" aria-hidden="true" />
                </span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </Section>
  );
}
