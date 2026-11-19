import React, { useEffect, useRef, useState } from "react";
import { ArrowUpRight, CalendarDays, FileText, Github, Globe, Linkedin, Mail, Moon, Sun } from "lucide-react";
import { describe, hostLabel, initials, introLabels, safeEmail, safeHref, sectionsOf, splitSubtitle } from "../lib/portfolioView.js";
import "../styles/portfolio.css";

/**
 * A candidate's portfolio, as a visitor sees it. Used by the public page (/p/:username) and by the in-app previews.
 *
 * `data` is the published snapshot (or the draft): { identity, contact, socials, projects, experience, education, hacks,
 * research, custom }. Every string is user text and is rendered as text; links only if they are plain http(s) URLs and the
 * email only if it is a valid address (lib/portfolioView.js). Sections with nothing in them are not rendered, so a thin
 * portfolio is a short, tidy page rather than a page of empty headings.
 */

const THEME_KEY = "jingalala:portfolio-theme";
const readTheme = () => {
  try {
    const t = window.localStorage.getItem(THEME_KEY);
    return t === "light" || t === "dark" ? t : "auto";
  } catch {
    return "auto";
  }
};
const systemDark = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
const reducedMotion = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Fade sections in as they scroll into view. Content is visible without JS or IntersectionObserver. */
function useReveal(rootRef, deps) {
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;
    const items = [...root.querySelectorAll(".pf-reveal")];
    if (typeof IntersectionObserver !== "function" || reducedMotion()) {
      items.forEach((el) => el.classList.add("in"));
      return undefined;
    }
    root.classList.add("pf-js");
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" });
    items.forEach((el) => io.observe(el));
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}

/** The hero's rotating label: one at a time (every 2.6 s), or all of them listed when the visitor prefers reduced motion. */
function Rotor({ labels }) {
  const [i, setI] = useState(0);
  const still = reducedMotion();
  useEffect(() => {
    if (labels.length < 2 || still) return undefined;
    const t = setInterval(() => setI((n) => (n + 1) % labels.length), 2600);
    return () => clearInterval(t);
  }, [labels, still]);
  if (!labels.length) return null;
  return (
    <div className="pf-rotor" aria-label={labels.join(", ")}>
      <span className="pf-dot" aria-hidden="true" />
      <span className="pf-rotor-word" key={still ? "all" : i} aria-hidden="true">{still ? labels.join(" / ") : labels[i]}</span>
    </div>
  );
}

function Body({ item, className = "" }) {
  const { lead, bullets } = describe(item.description);
  return (
    <>
      {lead.map((p, k) => <p key={k} className={`pf-lead ${className}`}>{p}</p>)}
      {bullets.length > 0 && <ul className="pf-bullets">{bullets.map((b, k) => <li key={k}>{b}</li>)}</ul>}
    </>
  );
}

function Role({ item, delay }) {
  const { primary, period } = splitSubtitle(item.subtitle);
  return (
    <li className="pf-tl-item pf-reveal" style={{ "--d": `${delay}ms` }}>
      <article className="pf-card">
        <div className="pf-card-top"><h3>{item.title}</h3>{period && <span className="pf-period">{period}</span>}</div>
        {primary && <p className="pf-sub">{primary}</p>}
        <Body item={item} />
      </article>
    </li>
  );
}

function Project({ item, delay }) {
  const link = safeHref(item.subtitle);
  return (
    <li className="pf-reveal" style={{ "--d": `${delay}ms` }}>
      <article className="pf-card pf-project">
        <h3>{item.title}</h3>
        {!link && item.subtitle && <p className="pf-sub">{item.subtitle}</p>}
        <Body item={item} />
        {link && (
          <a className="pf-visit" href={link} target="_blank" rel="noopener noreferrer">
            {hostLabel(link) || "View project"} <ArrowUpRight aria-hidden="true" />
          </a>
        )}
      </article>
    </li>
  );
}

function Compact({ title, items }) {
  if (!items.length) return null;
  return (
    <div>
      <h3 className="pf-h3">{title}</h3>
      <ul className="pf-list">
        {items.map((it, k) => {
          const { primary, period } = splitSubtitle(it.subtitle);
          const link = safeHref(it.subtitle);
          return (
            <li key={it.id || k} className="pf-reveal" style={{ "--d": `${k * 60}ms` }}>
              <article className="pf-card">
                <div className="pf-card-top"><h3>{it.title}</h3>{period && <span className="pf-period">{period}</span>}</div>
                {link
                  ? <p className="pf-sub"><a href={link} target="_blank" rel="noopener noreferrer">{hostLabel(link)}</a></p>
                  : primary && <p className="pf-sub">{primary}</p>}
                <Body item={it} />
              </article>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

const withTitle = (list) => (Array.isArray(list) ? list.filter((x) => x && String(x.title || "").trim()) : []);

export default function PortfolioView({ data, embedded = false }) {
  const d = data || {};
  const id = d.identity || {};
  const contact = d.contact || {};
  const socials = d.socials || {};
  const rootRef = useRef(null);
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

  useReveal(rootRef, [d]);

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

  const dark = theme === "dark" || (theme === "auto" && systemDark());
  const toggleTheme = () => {
    const next = dark ? "light" : "dark";
    setTheme(next);
    try { window.localStorage.setItem(THEME_KEY, next); } catch { /* the choice just isn't remembered */ }
  };

  const socialLinks = [
    github && { href: github, label: "GitHub", icon: <Github aria-hidden="true" /> },
    linkedin && { href: linkedin, label: "LinkedIn", icon: <Linkedin aria-hidden="true" /> },
    x && { href: x, label: "X", icon: <span aria-hidden="true">X</span> },
    website && { href: website, label: "Website", icon: <Globe aria-hidden="true" /> },
  ].filter(Boolean);

  return (
    <div ref={rootRef} className={`pf${embedded ? " pf-embedded" : ""}`} data-theme={theme === "auto" ? undefined : theme}>
      <header className="pf-nav">
        <div className="pf-wrap pf-nav-in">
          <a className="pf-badge" href="#pf-top" aria-label={`${name}, back to the top`}>{initials(name)}</a>
          <a className="pf-nav-name" href="#pf-top">{name}</a>
          <nav className="pf-links" aria-label="Sections">
            {sections.map((s) => (
              <a key={s.id} href={`#pf-${s.id}`} aria-current={active === s.id ? "true" : undefined}>{s.label}</a>
            ))}
          </nav>
          <button type="button" className="pf-iconbtn" onClick={toggleTheme} aria-label={dark ? "Switch to the light theme" : "Switch to the dark theme"}>
            {dark ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
          </button>
        </div>
      </header>

      <main id="pf-top">
        <section className="pf-hero">
          <div className="pf-wrap">
            <Rotor labels={labels} />
            <h1 className="pf-name pf-reveal">{name}</h1>
            {id.jobTitle && <p className="pf-role pf-reveal" style={{ "--d": "80ms" }}><span className="pf-mark">{id.jobTitle}</span></p>}
            {id.tagline && <p className="pf-tagline pf-reveal" style={{ "--d": "140ms" }}>{id.tagline}</p>}
            <div className="pf-cta pf-reveal" style={{ "--d": "200ms" }}>
              {email && <a className="pf-btn pf-btn-primary" href={`mailto:${email}`}><Mail aria-hidden="true" />Get in touch</a>}
              {resume && <a className="pf-btn" href={resume} target="_blank" rel="noopener noreferrer"><FileText aria-hidden="true" />Résumé</a>}
              {calendar && <a className="pf-btn" href={calendar} target="_blank" rel="noopener noreferrer"><CalendarDays aria-hidden="true" />Book a call</a>}
            </div>
            {socialLinks.length > 0 && (
              <div className="pf-social pf-reveal" style={{ "--d": "260ms" }}>
                {socialLinks.map((s) => (
                  <a key={s.label} href={s.href} target="_blank" rel="noopener noreferrer" aria-label={s.label} title={s.label}>{s.icon}</a>
                ))}
              </div>
            )}
          </div>
        </section>

        {has("about") && (
          <section id="pf-about" className="pf-section">
            <div className="pf-wrap">
              <div className="pf-eyebrow pf-reveal">About</div>
              <div className={`pf-about${bio.length && skills.length ? " has-both" : ""}`}>
                {bio.length > 0 && <div className="pf-bio pf-reveal">{bio.map((p, k) => <p key={k}>{p}</p>)}</div>}
                {skills.length > 0 && (
                  <div className="pf-reveal" style={{ "--d": "100ms" }}>
                    <h2 className="pf-h3">Skills</h2>
                    <ul className="pf-skills">{skills.map((s) => <li key={s} className="pf-skill">{s}</li>)}</ul>
                    <p className="pf-skills-count">{skills.length} skills</p>
                  </div>
                )}
              </div>
            </div>
          </section>
        )}

        {experience.length > 0 && (
          <section id="pf-experience" className="pf-section">
            <div className="pf-wrap">
              <div className="pf-eyebrow pf-reveal">Experience</div>
              <h2 className="pf-h2 pf-reveal">Where I've worked</h2>
              <ol className="pf-timeline" style={{ listStyle: "none" }}>
                {experience.map((e, k) => <Role key={e.id || k} item={e} delay={Math.min(k, 4) * 70} />)}
              </ol>
            </div>
          </section>
        )}

        {projects.length > 0 && (
          <section id="pf-projects" className="pf-section">
            <div className="pf-wrap">
              <div className="pf-eyebrow pf-reveal">Projects</div>
              <h2 className="pf-h2 pf-reveal">Things I've built</h2>
              <ul className="pf-grid">{projects.map((p, k) => <Project key={p.id || k} item={p} delay={(k % 2) * 90} />)}</ul>
            </div>
          </section>
        )}

        {education.length > 0 && (
          <section id="pf-education" className="pf-section">
            <div className="pf-wrap">
              <div className="pf-eyebrow pf-reveal">Education</div>
              <h2 className="pf-h2 pf-reveal">Where I studied</h2>
              <ul className="pf-list">
                {education.map((e, k) => {
                  const { primary, period } = splitSubtitle(e.subtitle);
                  return (
                    <li key={e.id || k} className="pf-reveal" style={{ "--d": `${Math.min(k, 4) * 70}ms` }}>
                      <article className="pf-card">
                        <div className="pf-card-top"><h3>{e.title}</h3>{period && <span className="pf-period">{period}</span>}</div>
                        {primary && <p className="pf-sub">{primary}</p>}
                        <Body item={e} />
                      </article>
                    </li>
                  );
                })}
              </ul>
            </div>
          </section>
        )}

        {has("more") && (
          <section id="pf-more" className="pf-section">
            <div className="pf-wrap">
              <div className="pf-eyebrow pf-reveal">More</div>
              {(hacks.length > 0 || research.length > 0) && (
                <div className={`pf-two${hacks.length && research.length ? " cols-2" : ""}`}>
                  <Compact title="Hackathons and hacks" items={hacks} />
                  <Compact title="Research" items={research} />
                </div>
              )}
              {custom.length > 0 && (
                <div className="pf-custom">
                  {custom.map((c, k) => (
                    <div key={c.id || k} className="pf-reveal">
                      {c.title && <h2 className="pf-h3">{c.title}</h2>}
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
              <div className="pf-eyebrow pf-reveal">Contact</div>
              <h2 className="pf-h2 pf-reveal">Let's talk.</h2>
              {email && <div className="pf-reveal"><a className="pf-big-mail" href={`mailto:${email}`}>{email}</a></div>}
              <div className="pf-cta pf-reveal">
                {calendar && <a className="pf-btn pf-btn-primary" href={calendar} target="_blank" rel="noopener noreferrer"><CalendarDays aria-hidden="true" />Book a call</a>}
                {resume && <a className="pf-btn" href={resume} target="_blank" rel="noopener noreferrer"><FileText aria-hidden="true" />Résumé</a>}
                {website && <a className="pf-btn" href={website} target="_blank" rel="noopener noreferrer"><Globe aria-hidden="true" />{hostLabel(website)}</a>}
              </div>
              {socialLinks.length > 0 && (
                <div className="pf-social pf-reveal">
                  {socialLinks.map((s) => (
                    <a key={s.label} href={s.href} target="_blank" rel="noopener noreferrer" aria-label={s.label} title={s.label}>{s.icon}</a>
                  ))}
                </div>
              )}
            </div>
          </section>
        )}
      </main>

      <footer className="pf-footer">
        <div className="pf-wrap pf-footer-in">
          <span>&copy; {new Date().getFullYear()} {name}</span>
          <span>Made with <a href="https://jingalala.work" target="_blank" rel="noopener">Jingalala</a></span>
        </div>
      </footer>
    </div>
  );
}
