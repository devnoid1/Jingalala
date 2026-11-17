/**
 * Photo registry. Self-hosted files in public/assets/images/<name>-<width>.jpg (three widths each), all from Pexels
 * (free for commercial use, no attribution required; credits kept here and in docs/design-system/README.md).
 *
 * Rules for photos on this site:
 *  - Product context only (desks, laptops, planners, study spaces). Never presented as customers, never a testimonial,
 *    never with a name or a quote: stock people are not users and implying otherwise is misleading.
 *  - `width`/`height` are the intrinsic size of the default file: they reserve the space, so images cause no layout shift.
 *  - Content photos get real alt text; purely decorative uses pass alt="" (the component then hides them from assistive tech).
 */
export const PHOTOS = {
  "students-library": {
    width: 960, height: 640, widths: [640, 960],
    alt: "A student typing on a laptop next to an open book in a library",
    credit: { author: "Ludovic Delot", url: "https://www.pexels.com/photo/a-student-sitting-in-a-library-and-with-a-laptop-and-studying-16420237/" },
  },
  "desk-planner": {
    width: 960, height: 1438, widths: [640, 960],
    alt: "A laptop and an open planner with a pen on a clean glass desk",
    credit: { author: "Pexels contributor", url: "https://www.pexels.com/photo/workplace-with-laptop-and-opened-notebook-with-pen-5712142/" },
  },
  "desk-notebook": {
    width: 960, height: 1439, widths: [640, 960, 1440],
    alt: "A closed laptop, a green notebook and a cup of coffee on a wooden desk",
    credit: { author: "Pexels contributor", url: "https://www.pexels.com/photo/minimalist-desk-setup-with-laptop-and-notebook-30234378/" },
  },
};
