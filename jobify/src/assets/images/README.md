# Image assets

Photos live in `public/assets/images/` as `<name>-<width>.jpg` (three widths each) and are registered in `src/data/images.js`
(intrinsic size, alt text, credit). Render them with `src/components/Photo.jsx`; never hotlink.

Source: Pexels (free for commercial use, no attribution required; credits are recorded in the registry). Pinterest images are
not licensed for reuse and must not be added. Stock people must never be presented as customers or testimonials.

To add one: download three widths from `images.pexels.com/photos/<id>/pexels-photo-<id>.jpeg?auto=compress&cs=tinysrgb&w=<width>`,
add an entry to `PHOTOS` with the real pixel size of the default file, and give it descriptive alt text (or use it `decorative`).
