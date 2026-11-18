import React from "react";
import { Check, Calendar, Search, FileText, CheckCircle2, Clock, Filter, Briefcase } from "lucide-react";
import { Link } from "react-router-dom";
import Section from "./Section.jsx";
import Reveal from "./ui/Reveal.jsx";
import { SITE_CONTENT } from "../data/siteContent.js";
import { cn } from "../lib/utils.js";

export default function EverythingYouNeed() {
  const { everythingYouNeed } = SITE_CONTENT;

  return (
    <Section className="py-16 md:py-24 bg-cream border-t border-line-soft">
      <div className="mx-auto max-w-[820px] text-center">
        {/* Eyebrow */}
        <div className="tag-chip tag-lilac mb-4">
          <span>{everythingYouNeed.eyebrow}</span>
        </div>

        {/* Heading */}
        <Reveal>
          <h2 className="font-display text-section-h2 text-ink tracking-tight">
            {everythingYouNeed.heading}
          </h2>
          <p className="mt-3.5 mx-auto max-w-[480px] font-body text-[15px] sm:text-[16px] text-muted leading-relaxed">
            {everythingYouNeed.description}
          </p>
        </Reveal>
      </div>

      {/* 2x2 Feature Grid */}
      <div className="mt-12 md:mt-16 mx-auto max-w-[1040px] grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* CARD 01: Application Tracking */}
        <div className="rounded-2xl bg-white border border-line p-6 sm:p-7 flex flex-col justify-between shadow-subtle hover:border-line-strong transition-colors">
          {/* Mini UI Demonstration */}
          <div className="w-full rounded-xl bg-forest text-white p-4 mb-6 shadow-inner text-left font-body">
            <div className="flex items-center justify-between text-[12px] text-white/60 mb-3 pb-2 border-b border-white/10">
              <span className="font-medium text-white/80">Application Pipeline</span>
              <span className="text-[#4ADE80]">Active Synced</span>
            </div>
            <div className="space-y-2 text-[12px]">
              <div className="p-2 rounded bg-white/5 border border-white/10 flex items-center justify-between">
                <div>
                  <div className="font-medium text-white">Harbor Systems · Full Stack</div>
                  <div className="text-[12px] text-white/50">Applied 3 days ago</div>
                </div>
                <span className="px-2 py-0.5 rounded bg-blue-500/20 text-blue-300 text-[12px]">Under Review</span>
              </div>
              <div className="p-2 rounded bg-white/5 border border-white/10 flex items-center justify-between">
                <div>
                  <div className="font-medium text-white">Northwind Labs · Product Design</div>
                  <div className="text-[12px] text-white/50">Applied 1 week ago</div>
                </div>
                <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[12px]">Interview Round 2</span>
              </div>
            </div>
          </div>

          <div>
            <span className="text-[12px] font-body font-semibold text-brand-deep tracking-wider uppercase">
              {everythingYouNeed.cards[0].eyebrow}
            </span>
            <h3 className="font-display font-medium text-card-h3 text-ink mt-1 mb-2">
              {everythingYouNeed.cards[0].title}
            </h3>
            <p className="font-body text-[14px] text-muted leading-relaxed">
              {everythingYouNeed.cards[0].description}
            </p>
          </div>
        </div>

        {/* CARD 02: Smart Job Discovery */}
        <div className="rounded-2xl bg-white border border-line p-6 sm:p-7 flex flex-col justify-between shadow-subtle hover:border-line-strong transition-colors">
          {/* Mini UI Demonstration */}
          <div className="w-full rounded-xl bg-cream-2 border border-line p-4 mb-6 text-left font-body">
            <div className="flex items-center gap-2 mb-3">
              <Search className="w-3.5 h-3.5 text-muted" />
              <span className="text-[12px] font-medium text-ink">Search Preferences</span>
            </div>
            <div className="flex flex-wrap gap-1.5 mb-3">
              <span className="px-2.5 py-1 rounded-full bg-white border border-line text-[12px] text-ink font-medium">Remote only</span>
              <span className="px-2.5 py-1 rounded-full bg-white border border-line text-[12px] text-ink font-medium">Software Engineer</span>
              <span className="px-2.5 py-1 rounded-full bg-forest text-white text-[12px] font-medium">$120k+</span>
            </div>
            <div className="p-2.5 rounded-lg bg-white border border-line text-[12px]">
              <div className="font-medium text-ink">18 roles match your preferences</div>
              <div className="text-[12px] text-muted">Ranked by how well each fits your profile</div>
            </div>
          </div>

          <div>
            <span className="text-[12px] font-body font-semibold text-brand-deep tracking-wider uppercase">
              {everythingYouNeed.cards[1].eyebrow}
            </span>
            <h3 className="font-display font-medium text-card-h3 text-ink mt-1 mb-2">
              {everythingYouNeed.cards[1].title}
            </h3>
            <p className="font-body text-[14px] text-muted leading-relaxed">
              {everythingYouNeed.cards[1].description}
            </p>
          </div>
        </div>

        {/* CARD 03: Resume Management */}
        <div className="rounded-2xl bg-white border border-line p-6 sm:p-7 flex flex-col justify-between shadow-subtle hover:border-line-strong transition-colors">
          {/* Mini UI Demonstration */}
          <div className="w-full rounded-xl bg-cream-2 border border-line p-4 mb-6 text-left font-body">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <FileText className="w-4 h-4 text-ink" />
                <span className="text-[12px] font-medium text-ink">Targeted Career Profile</span>
              </div>
              <span className="text-[11px] px-1.5 py-0.5 rounded bg-[#DCFCE7] text-[#15803D] font-medium">Updated</span>
            </div>
            <div className="space-y-1.5 p-2.5 rounded-lg bg-white border border-line text-[12px] text-muted">
              <div className="flex items-center gap-1.5 text-ink font-medium">
                <Check className="w-3 h-3 text-success" />
                <span>Primary: Full Stack & React Specialist Resume</span>
              </div>
              <div className="flex items-center gap-1.5">
                <Check className="w-3 h-3 text-success" />
                <span>Secondary: Systems & Architecture Resume</span>
              </div>
            </div>
          </div>

          <div>
            <span className="text-[12px] font-body font-semibold text-brand-deep tracking-wider uppercase">
              {everythingYouNeed.cards[2].eyebrow}
            </span>
            <h3 className="font-display font-medium text-card-h3 text-ink mt-1 mb-2">
              {everythingYouNeed.cards[2].title}
            </h3>
            <p className="font-body text-[14px] text-muted leading-relaxed">
              {everythingYouNeed.cards[2].description}
            </p>
          </div>
        </div>

        {/* CARD 04: Organized Follow-Ups */}
        <div className="rounded-2xl bg-white border border-line p-6 sm:p-7 flex flex-col justify-between shadow-subtle hover:border-line-strong transition-colors">
          {/* Mini UI Demonstration */}
          <div className="w-full rounded-xl bg-cream-2 border border-line p-4 mb-6 text-left font-body">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Calendar className="w-4 h-4 text-ink" />
                <span className="text-[12px] font-medium text-ink">Upcoming Milestones</span>
              </div>
              <span className="text-[12px] text-muted">This Week</span>
            </div>
            <div className="space-y-1.5">
              <div className="p-2 rounded bg-white border border-line flex items-center justify-between text-[12px]">
                <span className="font-medium text-ink">Acme Corp Technical Interview</span>
                <span className="text-[#D99A22] font-medium">Tomorrow 10 AM</span>
              </div>
              <div className="p-2 rounded bg-white border border-line flex items-center justify-between text-[12px]">
                <span className="text-muted">Follow up with Cedar Works recruiter</span>
                <span className="text-muted">Friday</span>
              </div>
            </div>
          </div>

          <div>
            <span className="text-[12px] font-body font-semibold text-brand-deep tracking-wider uppercase">
              {everythingYouNeed.cards[3].eyebrow}
            </span>
            <h3 className="font-display font-medium text-card-h3 text-ink mt-1 mb-2">
              {everythingYouNeed.cards[3].title}
            </h3>
            <p className="font-body text-[14px] text-muted leading-relaxed">
              {everythingYouNeed.cards[3].description}
            </p>
          </div>
        </div>
      </div>

      <div className="mt-12 flex flex-col items-center justify-center gap-3 sm:flex-row">
        <Link to="/demo/resume" className="inline-flex h-[46px] items-center justify-center rounded-[10px] border border-brand-200 bg-brand-50 px-6 font-body text-[14.5px] font-medium text-brand-800 transition-colors hover:bg-brand-100">
          Try the demo workspace
        </Link>
        <Link to="/pricing" className="inline-flex h-[46px] items-center justify-center rounded-[10px] bg-white px-6 font-body text-[14.5px] font-medium text-ink border border-line transition-colors hover:bg-cream-2">
          See plans and pricing
        </Link>
      </div>
    </Section>
  );
}
