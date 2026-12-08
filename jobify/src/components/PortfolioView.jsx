import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Moon, Sun } from "lucide-react";
import {
  currentRole, describe, hostLabel, impactLines, introLabels, motionPlan, safeEmail, safeHref, sectionsOf, skillGroups, splitFigures,
  splitSubtitle, statsOf,
} from "../lib/portfolioView.js";
import "../styles/portfolio.css";

/**
 * A candidate's portfolio, as a visitor sees it. Used by the public page (/p/:username) and by the in-app previews.
 *
 * `data` is the published snapshot (or the draft): { identity, contact, socials, projects, experience, education, hacks, research,
 * custom }. Every string is user text and is rendered as text; a link is followed only if it is a plain http(s) URL and the email
 * only if it is a valid address (lib/portfolioView.js). A section with nothing in it is not rendered.
 *
 * The page is complete and readable with no JavaScript motion at all. Enhancements are loaded on demand and only where the device
 * allows (`motionPlan`): GSAP (lib/portfolioMotion.js) for the load sequence, the timeline, counters and tilt, and three.js
 * (lib/portfolioScene.js) for the skills constellation in the hero. Both are dynamic imports, so they are not part of this file's
 * chunk and a visitor who prefers reduced motion, is on a phone or has "save data" on never downloads them.
 *
 * The sections beyond what the owner typed are all derived from it, never invented: Currently (the role that ends in Present), At a
 * glance (counted), Results (their own bullets that contain a figure) and Toolbox (their skills, grouped).
 */

const THEME_KEY = "jingalala:portfolio-theme";
const FONTS = "https://fonts.googleapis.com/css2?family=Syne:wght@500;600;700;800&family=Newsreader:ital,opsz,wght@0,6..72,400..600;1,6..72,400&display=swap";

const readTheme = () => {
  try {
    const t = window.localStorage.getItem(THEME_KEY);
    return t === "light" || t === "dark" ? t : "auto";
  } catch {
    return "auto";
  }
};
const media = (q) => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(q).matches;
const systemDark = () => media("(prefers-color-scheme: dark)");

function hasWebGL() {
  try {
    const c = document.createElement("canvas");
    const gl = c.getContext("webgl2") || c.getContext("webgl");
    if (!gl) return false;
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  }
}

/** The page's two typefaces (Syne for display and UI, Newsreader for reading), loaded once, only on this page. */
function ensureFonts() {
  if (typeof document === "undefined" || document.querySelector("link[data-pf-fonts]")) return;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = FONTS;
  link.setAttribute("data-pf-fonts", "");
  document.head.appendChild(link);
}

function SplitName({ name }) {
  const words = name.split(/\s+/).filter(Boolean);
  const long = words.reduce((m, w) => Math.max(m, w.length), 0) > 11;
  return (
    <h1 className={`pf-name${long ? " pf-name-long" : ""}`} aria-label={name}>
      {words.map((w, i) => (
        <React.Fragment key={i}>
          <span className="pf-word" aria-hidden="true">{[...w].map((c, k) => <span className="pf-char" key={k}>{c}</span>)}</span>
          {i < words.length - 1 && " "}
        </React.Fragment>
      ))}
    </h1>
  );
}

function Body({ item }) {
  const { lead, bullets } = describe(item.description);
  return (
    <>
      {lead.map((p, k) => <p key={k} className="pf-lead">{p}</p>)}
      {bullets.length > 0 && <ul className="pf-bullets">{bullets.map((b, k) => <li key={k}>{b}</li>)}</ul>}
    </>
  );
}

function Row({ item }) {
  const { primary, period } = splitSubtitle(item.subtitle);
  const link = safeHref(item.subtitle);
  return (
    <li className="pf-row">
      <div className="pf-row-top"><h3>{item.title}</h3>{period && <span className="pf-period">{period}</span>}</div>
      {link
        ? <p className="pf-sub"><a href={link} target="_blank" rel="noopener noreferrer">{hostLabel(link)}</a></p>
        : primary && <p className="pf-sub">{primary}</p>}
      <Body item={item} />
    </li>
  );
}

const withTitle = (list) => (Array.isArray(list) ? list.filter((x) => x && String(x.title || "").trim()) : []);

export default function PortfolioView({ data, embedded = false }) {
  const d = data || {};
  const id = d.identity || {};
  const contact = d.contact || {};
  const socials = d.socials || {};
  const rootRef = useRef(null);
  const sceneRef = useRef(null);
  const sceneApi = useRef(null);
  const [theme, setTheme] = useState(embedded ? "auto" : readTheme);
  const [active, setActive] = useState("");

  const name = (id.fullName || "").trim() || "Your name";
  const labels = introLabels(id.introLabels);
  const sections = sectionsOf(d);
  const has = (sid) => sections.some((s) => s.id === sid);
  const skills = Array.isArray(id.skills) ? id.skills.filter(Boolean) : [];
  const bio = String(id.bio || "").split(/\n{2,}|\r\n\r\n/).map((p) => p.trim()).filter(Boolean);
  const experience = withTitle(d.experience);
  const projects = withTitle(d.projects);
  const education = withTitle(d.education);
  const hacks = withTitle(d.hacks);
  const research = withTitle(d.research);
  const custom = (Array.isArray(d.custom) ? d.custom : []).filter((c) => c && (c.title || c.body));
  const email = safeEmail(contact.email);
  const website = safeHref(contact.website);
  const calendar = safeHref(contact.calendar);
  const resume = safeHref(contact.resume);
  const github = safeHref(socials.github);
  const linkedin = safeHref(socials.linkedin);
  const x = safeHref(socials.x);
  const now = currentRole(experience);
  const stats = statsOf(d);
  const results = impactLines(experience, projects);
  const groups = skillGroups(skills);

  const dark = theme === "dark" || (theme === "auto" && systemDark());
  const darkRef = useRef(dark);
  darkRef.current = dark;

  // What this device may animate. Decided once per mount.
  const plan = useMemo(
    () => motionPlan({
      embedded,
      reducedMotion: media("(prefers-reduced-motion: reduce)"),
      saveData: Boolean(typeof navigator !== "undefined" && navigator.connection && navigator.connection.saveData),
      cores: typeof navigator !== "undefined" ? navigator.hardwareConcurrency : undefined,
      memory: typeof navigator !== "undefined" ? navigator.deviceMemory : undefined,
      width: typeof window !== "undefined" ? window.innerWidth : 1280,
      webgl: typeof document !== "undefined" ? hasWebGL() : false,
    }),
    [embedded],
  );

  useEffect(ensureFonts, []);

  // Hide the lines the load sequence will bring in (CSS keys off .pf-js) before the first paint, and put them back if the
  // enhancement does not start, so the page can never be left blank.
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!plan.gsap || !root) return undefined;
    root.classList.add("pf-js");
    return () => root.classList.remove("pf-js");
  }, [plan]);

  useEffect(() => {
    const root = rootRef.current;
    if (!plan.gsap || !root) return undefined;
    let dead = false;
    let stop = () => {};
    const giveUp = setTimeout(() => { if (!root.dataset.pfReady) root.classList.remove("pf-js"); }, 6000);
    (async () => {
      try {
        let scene = null;
        if (plan.scene && sceneRef.current) {
          const mod = await import("../lib/portfolioScene.js");
          if (dead) return;
          scene = mod.mountScene(sceneRef.current, { count: skills.length, seed: d.username || name, theme: darkRef.current ? "dark" : "light" });
          sceneApi.current = scene;
        }
        const { startMotion } = await import("../lib/portfolioMotion.js");
        if (dead) { scene?.dispose(); return; }
        const undo = await startMotion(root, { scene });
        root.dataset.pfReady = "1";
        stop = () => { undo(); scene?.dispose(); sceneApi.current = null; };
        if (dead) stop();
      } catch {
        root.classList.remove("pf-js");           // the enhancement failed to load: show everything as it is
      }
    })();
    return () => { dead = true; clearTimeout(giveUp); stop(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan, d.username, name, skills.length]);

  useEffect(() => { sceneApi.current?.setTheme(dark ? "dark" : "light"); }, [dark]);

  // Highlight the section being read in the top bar.
  useEffect(() => {
    if (embedded || typeof IntersectionObserver !== "function") return undefined;
    const els = sections.map((s) => document.getElementById(`pf-${s.id}`)).filter(Boolean);
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) setActive(e.target.id.replace("pf-", "")); });
    }, { rootMargin: "-40% 0px -55% 0px" });
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [embedded, sections.map((s) => s.id).join(",")]);

  const toggleTheme = () => {
    const next = dark ? "light" : "dark";
    setTheme(next);
    try { window.localStorage.setItem(THEME_KEY, next); } catch { /* the choice just isn't remembered */ }
  };

  // Inside the app (the preview dialog) the page is one region of a bigger page: no second banner/main/contentinfo landmark, and its
  // section links scroll within it instead of changing the app's address.
  const Banner = embedded ? "div" : "header";
  const Main = embedded ? "div" : "main";
  const Foot = embedded ? "div" : "footer";
  const jump = embedded ? (e) => {
    e.preventDefault();
    const t = e.currentTarget.getAttribute("href").slice(1);
    rootRef.current?.querySelector(`[id="${t}"]`)?.scrollIntoView({ behavior: media("(prefers-reduced-motion: reduce)") ? "auto" : "smooth", block: "start" });
  } : undefined;

  const social = [
    github && { href: github, label: "GitHub" },
    linkedin && { href: linkedin, label: "LinkedIn" },
    x && { href: x, label: "X" },
    website && { href: website, label: hostLabel(website) || "Website" },
  ].filter(Boolean);

  return (
    <div ref={rootRef} className={`pf${embedded ? " pf-embedded" : ""}`} data-theme={theme === "auto" ? undefined : theme}>
      <Banner className="pf-nav">
        <div className="pf-wrap pf-nav-in">
          <a className="pf-nav-name" href="#pf-top" onClick={jump}>{name}</a>
          <nav className="pf-links" aria-label={embedded ? "Portfolio sections (preview)" : "Sections"}>
            {sections.map((s) => (
              <a key={s.id} href={`#pf-${s.id}`} onClick={jump} aria-current={active === s.id ? "true" : undefined}>{s.label}</a>
            ))}
          </nav>
          <button type="button" className="pf-iconbtn" onClick={toggleTheme} aria-label={dark ? "Switch to the light theme" : "Switch to the dark theme"}>
            {dark ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
          </button>
        </div>
        <div className="pf-progress" aria-hidden="true" />
      </Banner>

      <Main id="pf-top">
        <section className="pf-hero" data-pf-hero>
          <div className="pf-scene" ref={sceneRef} aria-hidden="true" />
          <div className="pf-hero-in">
            <SplitName name={name} />
            {id.jobTitle && <p className="pf-title" data-pf-in>{id.jobTitle}</p>}
            {id.tagline && <p className="pf-tagline" data-pf-in>{id.tagline}</p>}
            {labels.length > 0 && <p className="pf-also" data-pf-in>{labels.join(", ")}</p>}
            {(email || resume || calendar) && (
              <div className="pf-cta" data-pf-in>
                {email && <a className="pf-btn pf-btn-primary" href={`mailto:${email}`}>Get in touch</a>}
                {resume && <a className="pf-btn" href={resume} target="_blank" rel="noopener noreferrer">Résumé</a>}
                {calendar && <a className="pf-btn" href={calendar} target="_blank" rel="noopener noreferrer">Book a call</a>}
              </div>
            )}
            {now && (
              <p className="pf-now" data-pf-in>
                <span className="pf-now-dot" aria-hidden="true" />
                Currently {now.title}{now.company ? ` at ${now.company}` : ""}
              </p>
            )}
            {social.length > 0 && (
              <ul className="pf-social" data-pf-in>
                {social.map((s) => <li key={s.label}><a href={s.href} target="_blank" rel="noopener noreferrer">{s.label}</a></li>)}
              </ul>
            )}
          </div>
        </section>

        {stats.length > 0 && (
          <section className="pf-glance" aria-labelledby="pf-glance-h">
            <h2 id="pf-glance-h" className="pf-sr">At a glance</h2>
            <ul className="pf-wrap pf-stats">
              {stats.map((s) => (
                <li key={s.key}>
                  <strong {...(s.count ? { "data-count": s.value } : {})}>{s.value}</strong>
                  <span>{s.label}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {has("about") && (
          <section id="pf-about" className="pf-section">
            <div className="pf-wrap">
              <h2 className="pf-h2">About</h2>
              <div className={`pf-about${bio.length && skills.length ? " has-both" : ""}`}>
                {bio.length > 0 && <div className="pf-bio">{bio.map((p, k) => <p key={k}>{p}</p>)}</div>}
                {groups.length > 0 && (
                  <div className="pf-toolbox">
                    <h3 className="pf-h3">Toolbox</h3>
                    <dl>
                      {groups.map((g) => (
                        <div key={g.name || "all"}>
                          {g.name && <dt>{g.name}</dt>}
                          <dd>{g.items.join(", ")}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                )}
              </div>
            </div>
          </section>
        )}

        {results.length >= 2 && (
          <section id="pf-results" className="pf-section pf-results-band">
            <div className="pf-wrap">
              <h2 className="pf-h2">Results</h2>
              <ol className="pf-results">
                {results.map((r, k) => (
                  <li key={k}>
                    <p>{splitFigures(r.text).map((part, i) => (part.figure ? <b key={i} className="pf-fig">{part.text}</b> : part.text))}</p>
                    {r.from && <small>{r.from}</small>}
                  </li>
                ))}
              </ol>
            </div>
          </section>
        )}

        {experience.length > 0 && (
          <section id="pf-experience" className="pf-section">
            <div className="pf-wrap">
              <h2 className="pf-h2">Experience</h2>
              <div className="pf-timeline">
                <div className="pf-spine" aria-hidden="true"><div className="pf-spine-fill" /></div>
                <ol className="pf-roles">
                  {experience.map((e, k) => {
                    const { primary, period } = splitSubtitle(e.subtitle);
                    return (
                      <li className="pf-role" key={e.id || k}>
                        <span className="pf-role-dot" aria-hidden="true" />
                        <p className="pf-role-period">{period}</p>
                        <div className="pf-role-body">
                          <h3>{e.title}</h3>
                          {primary && <p className="pf-role-co">{primary}</p>}
                          <Body item={e} />
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </div>
            </div>
          </section>
        )}

        {projects.length > 0 && (
          <section id="pf-projects" className="pf-section">
            <div className="pf-wrap">
              <h2 className="pf-h2">Work</h2>
              <ul className="pf-work">
                {projects.map((p, k) => {
                  const link = safeHref(p.subtitle);
                  return (
                    <li key={p.id || k} className={`pf-tile pf-tilt${k === 0 ? " pf-tile-feature" : ""}`}>
                      <h3>{p.title}</h3>
                      {!link && p.subtitle && <p className="pf-sub">{p.subtitle}</p>}
                      <Body item={p} />
                      {link && <a className="pf-visit" href={link} target="_blank" rel="noopener noreferrer">{hostLabel(link) || "Visit project"}</a>}
                    </li>
                  );
                })}
              </ul>
            </div>
          </section>
        )}

        {education.length > 0 && (
          <section id="pf-education" className="pf-section">
            <div className="pf-wrap">
              <h2 className="pf-h2">Education</h2>
              <ul className="pf-rows">{education.map((e, k) => <Row key={e.id || k} item={e} />)}</ul>
            </div>
          </section>
        )}

        {has("more") && (
          <section id="pf-more" className="pf-section">
            <div className="pf-wrap">
              <h2 className="pf-h2">More</h2>
              <div className={`pf-two${hacks.length && research.length ? " cols-2" : ""}`}>
                {hacks.length > 0 && <div><h3 className="pf-h3">Hackathons and hacks</h3><ul className="pf-rows">{hacks.map((h, k) => <Row key={h.id || k} item={h} />)}</ul></div>}
                {research.length > 0 && <div><h3 className="pf-h3">Research</h3><ul className="pf-rows">{research.map((r, k) => <Row key={r.id || k} item={r} />)}</ul></div>}
              </div>
              {custom.length > 0 && (
                <div className="pf-custom">
                  {custom.map((c, k) => (
                    <div key={c.id || k}>
                      {c.title && <h3 className="pf-h3">{c.title}</h3>}
                      {c.body && <p>{c.body}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        )}

        {has("contact") && (
          <section id="pf-contact" className="pf-section pf-contact">
            <div className="pf-wrap">
              <h2 className="pf-h2">Contact</h2>
              {email && <a className="pf-big-mail" href={`mailto:${email}`}>{email.split("@")[0]}@<wbr />{email.split("@")[1]}</a>}
              {(calendar || resume) && (
                <div className="pf-cta">
                  {calendar && <a className="pf-btn pf-btn-primary" href={calendar} target="_blank" rel="noopener noreferrer">Book a call</a>}
                  {resume && <a className="pf-btn" href={resume} target="_blank" rel="noopener noreferrer">Download résumé</a>}
                </div>
              )}
              {social.length > 0 && <ul className="pf-social">{social.map((s) => <li key={s.label}><a href={s.href} target="_blank" rel="noopener noreferrer">{s.label}</a></li>)}</ul>}
            </div>
          </section>
        )}
      </Main>

      <Foot className="pf-footer">
        <div className="pf-wrap pf-footer-in">
          <span>&copy; {new Date().getFullYear()} {name}</span>
          <span>Made with <a href="https://jingalala.work" target="_blank" rel="noopener">Jingalala</a></span>
        </div>
      </Foot>
    </div>
  );
}
