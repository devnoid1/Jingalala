import React, { useEffect } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { SUPPORT_EMAIL } from "../data/siteContent.js";
import { PRIVACY, TERMS } from "../data/legal.js";

/**
 * Privacy Policy and Terms of Service. Text lives in data/legal.js; this only renders it.
 * Both pages must stay public and readable without JavaScript-gated auth: Google's OAuth verification
 * opens the privacy URL from the consent screen.
 */
function LegalPage({ doc, other }) {
  useEffect(() => {
    document.title = `${doc.title} | Jingalala`;
    window.scrollTo(0, 0);
  }, [doc.title]);

  return (
    <main id="main-content" className="py-16 sm:py-20 px-6 sm:px-8 bg-white">
      <article className="max-w-[760px] mx-auto">
        <Link
          to="/"
          className="inline-flex items-center gap-2 text-[13.5px] font-body text-[#626262] hover:text-[#161616] transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to home
        </Link>

        <h1 className="mt-6 font-display text-section-h2 text-[#161616] tracking-tight">{doc.title}</h1>
        <p className="mt-2 font-body text-[13.5px] text-[#888888]">Last updated {doc.updated}</p>
        <p className="mt-5 font-body text-[15.5px] text-[#444444] leading-relaxed">{doc.intro}</p>

        {doc.sections.map((s) => (
          <section key={s.heading} className="mt-9">
            <h2 className="font-display text-[20px] text-[#161616] tracking-tight">{s.heading}</h2>
            {s.paragraphs?.map((p) => (
              <p key={p} className="mt-3 font-body text-[15px] text-[#444444] leading-relaxed">{p}</p>
            ))}
            {s.items && (
              <ul className="mt-3 space-y-2 list-disc pl-5 font-body text-[15px] text-[#444444] leading-relaxed">
                {s.items.map((i) => <li key={i}>{i}</li>)}
              </ul>
            )}
          </section>
        ))}

        <section className="mt-10 pt-6 border-t border-[#F0F0F0] font-body text-[14.5px] text-[#626262] leading-relaxed">
          Questions? Email{" "}
          <a className="text-[#161616] underline" href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>.
          See also our <Link className="text-[#161616] underline" to={other.to}>{other.label}</Link>.
        </section>
      </article>
    </main>
  );
}

export const PrivacyPage = () => <LegalPage doc={PRIVACY} other={{ to: "/terms", label: "Terms of Service" }} />;
export const TermsPage = () => <LegalPage doc={TERMS} other={{ to: "/privacy", label: "Privacy Policy" }} />;
