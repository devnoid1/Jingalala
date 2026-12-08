import React from "react";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";
import ProductShot from "./ProductShot.jsx";

/**
 * Three situations a search starts from, each tied to a screen the product really has. There are no personas, outcomes or
 * numbers here: every line restates something the filters, the resume screen or the job screen does (data/siteContent.js FAQ,
 * data/tour.js). The thumbnail is the top-left of the real capture, so it is never redrawn or stretched.
 */
const SITUATIONS = [
  {
    title: "Early in your career",
    body: "Filter the board by years of experience, find internships in one click, and keep every application you send on one board.",
    img: ["jobs-filters", [1208, 790], [720, 1280], "The job board with its filters open: work mode, employment type, country, skills, years of experience and minimum salary."],
  },
  {
    title: "Moving up",
    body: "See how your resume reads against one posting and get stronger versions of your own lines. Nothing is invented and your format stays.",
    img: ["resume", [1208, 790], [720, 1280], "The resume screen for one job: an ATS match estimate with scores, then the keywords from the posting that the resume has and lacks."],
  },
  {
    title: "Changing direction",
    body: "Before you apply, see which skills a role shares with you, why it matches, and how each fit signal was scored.",
    img: ["job-detail", [1208, 790], [720, 1280], "A job open in the demo workspace, with its match score, why it matches and the skills you share."],
  },
];

export default function Audience() {
  return (
    <Section id="who" fullWidth className="band-air">
      <div className="wrap">
        <div className="mx-auto max-w-[760px] text-center">
          <Appear as="h2" className="font-display display-lg text-ink">Built for everyone who is searching.</Appear>
          <Appear as="p" delay={80} className="mx-auto mt-5 max-w-[34rem] lede">
            A first role, a next step or a change of direction: the same workspace, the same rule that nothing is sent without you.
          </Appear>
        </div>

        <ul className="mt-12 lg:mt-16 grid grid-cols-1 md:grid-cols-3 gap-5 lg:gap-6">
          {SITUATIONS.map((s, i) => (
            <Appear as="li" key={s.title} delay={i * 90}>
              <div className="audience h-full">
                <div className="crop"><ProductShot name={s.img[0]} size={s.img[1]} phone={s.img[2]} alt={s.img[3]} /></div>
                <div className="p-6 lg:p-7">
                  <h3 className="font-display display-sm text-ink">{s.title}</h3>
                  <p className="mt-3 text-body leading-relaxed text-ink-2">{s.body}</p>
                </div>
              </div>
            </Appear>
          ))}
        </ul>
        <p className="mt-6 text-center text-small text-muted">Captures are from the demo workspace, with sample data.</p>
      </div>
    </Section>
  );
}
