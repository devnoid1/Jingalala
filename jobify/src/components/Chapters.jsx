import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import Section from "./Section.jsx";
import Appear from "./Appear.jsx";
import ProductShot from "./ProductShot.jsx";
import { STAGES } from "../data/tour.js";

/**
 * The product, one chapter per stage of the search. Each is a real capture of the demo workspace (unedited, sample data) shown
 * large next to what that screen does, in the reviewed wording from data/tour.js. Chapters alternate sides and tone. One strong
 * capture per chapter, never distorted: the frame takes the image's own proportions.
 */
export default function Chapters() {
  return (
    <Section id="product" fullWidth className="band-air-tight">
      <div className="wrap flex flex-col gap-6 lg:gap-8">
        {STAGES.map((s, i) => {
          const flip = i % 2 === 1;
          return (
            <article key={s.id} id={`stage-${s.id}`} className="chapter scroll-mt-24" data-flip={flip} data-tone={flip ? "paper" : "cream"}>
              <Appear className="chapter-copy">
                <p className="label"><span className="chapter-n">{String(i + 1).padStart(2, "0")}</span> {s.name}</p>
                <h3 className="mt-4 font-display display-md text-ink">{s.title}</h3>
                <p className="mt-5 text-body-lg leading-relaxed text-ink-2">{s.body}</p>
                {s.extra && <p className="mt-4 text-body-lg leading-relaxed text-ink-2">{s.extra}</p>}
                <div className="mt-5 flex flex-wrap items-center gap-x-6">
                  <Link to={s.demo[1]} className="more-link">{s.demo[0]} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>
                  {s.demo2 && <Link to={s.demo2[1]} className="more-link">{s.demo2[0]} <ArrowRight className="w-4 h-4" aria-hidden="true" /></Link>}
                </div>
              </Appear>
              <Appear variant="frame" delay={90} className="chapter-pane">
                <figure className="shot w-full">
                  <div className="shot-crop">
                    <ProductShot name={s.img[0]} size={s.img[1]} phone={s.img[2]} alt={s.img[3]} />
                  </div>
                  <figcaption>Demo workspace, sample data.</figcaption>
                </figure>
              </Appear>
            </article>
          );
        })}
      </div>
    </Section>
  );
}
