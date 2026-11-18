import React from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Search, Filter, Briefcase, Calendar, CheckCircle2, Clock, AlertCircle } from "lucide-react";
import { SITE_CONTENT } from "../data/siteContent.js";
import { PLANS } from "../data/plans.js";
import { cn } from "../lib/utils.js";

export default function Hero() {
  const { hero } = SITE_CONTENT;

  return (
    <section
      id="top"
      className="relative w-full overflow-hidden pt-12 md:pt-20 pb-16 md:pb-24 bg-cream"
      aria-label="Introduction"
    >
      {/* Pastel geometry on the outer flanks (decoration only) */}
      <div className="hidden lg:block absolute left-0 top-28 w-[210px] h-[300px] shape-tri-sky opacity-80 pointer-events-none z-0" aria-hidden="true" />
      <div className="hidden lg:block absolute right-0 top-40 w-[170px] h-[260px] shape-tri-sun opacity-90 pointer-events-none z-0" aria-hidden="true" />
      <div className="hidden lg:block absolute right-[118px] top-32 w-3 h-3 shape-sq-brand pointer-events-none z-0" aria-hidden="true" />

      <div className="relative z-10 mx-auto w-full max-w-[1120px] px-6 md:px-8 text-center flex flex-col items-center">
        {/* Eyebrow Pill */}
        <div className="tag-chip tag-lilac mb-6">
          <span>{hero.eyebrow}</span>
        </div>

        {/* Main Headline */}
        <h1 className="font-display text-hero-h1 text-ink tracking-tight max-w-[820px]">
          {hero.headline}
        </h1>

        {/* Supporting Description */}
        <p className="mt-5 max-w-[560px] font-body text-[16px] md:text-[17px] text-muted leading-relaxed">
          {hero.description}
        </p>

        {/* CTA Buttons */}
        <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-3 w-full sm:w-auto">
          <Link
            to={hero.primaryCta.href}
            className="w-full sm:w-auto inline-flex items-center justify-center gap-2 h-[46px] px-7 rounded-[10px] bg-brand text-white text-[14.5px] font-medium transition-all duration-150 hover:bg-brand-hover active:scale-[0.98] shadow-sm"
          >
            <span>{hero.primaryCta.label}</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
          <Link
            to={hero.secondaryCta.href}
            className="w-full sm:w-auto inline-flex items-center justify-center h-[46px] px-6 rounded-[10px] bg-brand-50 border border-brand-200 text-brand-800 text-[14.5px] font-medium transition-all duration-150 hover:bg-brand-100 active:scale-[0.98]"
          >
            {hero.secondaryCta.label}
          </Link>
        </div>

        {/* The price and the terms sit right under the buttons: nothing about cost is hidden behind the click */}
        <p className="mt-4 max-w-[520px] font-body text-[13.5px] leading-relaxed text-muted">
          Basic is ${PLANS[0].intro.amount} for the first week, then ${PLANS[0].monthly}/month. All payments are final and non-refundable.{" "}
          <Link to="/pricing" className="font-medium text-brand-800 underline underline-offset-4 hover:text-brand-900">See plans</Link>
        </p>

        {/* Product Demonstration: Large Realistic Jingalala Dashboard Preview */}
        <div className="mt-14 md:mt-18 w-full max-w-[980px]">
          <div className="relative rounded-2xl bg-white border border-line shadow-app overflow-hidden text-left">
            {/* Top Window Bar */}
            <div className="h-10 px-4 bg-cream border-b border-line flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-line" />
                <span className="w-2.5 h-2.5 rounded-full bg-line" />
                <span className="w-2.5 h-2.5 rounded-full bg-line" />
                <span className="ml-3 text-[12px] font-body text-muted font-medium hidden sm:inline">
                  jingalala.work/app
                </span>
              </div>
              <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[12px] font-body text-muted bg-white border border-line">
                <span>Demo Workspace</span>
              </div>
            </div>

            {/* Application Main Layout */}
            <div className="flex flex-col md:flex-row min-h-[380px]">
              {/* Left Mini Sidebar */}
              <div className="hidden md:flex w-[200px] bg-cream border-r border-line p-4 flex-col justify-between shrink-0">
                <div className="space-y-4">
                  <div className="flex items-center gap-2 px-2 py-1 text-[13px] font-bold text-ink">
                    <div className="w-4 h-4 rounded bg-forest text-white flex items-center justify-center text-[11px]">J</div>
                    <span>My Job Hunt</span>
                  </div>
                  <nav className="space-y-1 text-[13px] font-body">
                    <div className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-cream-2 text-ink font-medium">
                      <span className="flex items-center gap-2">
                        <Briefcase className="w-3.5 h-3.5" />
                        Applications
                      </span>
                      <span className="text-[12px] px-1.5 py-0.2 rounded bg-white border border-line">5</span>
                    </div>
                    <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-muted hover:bg-cream-2">
                      <Search className="w-3.5 h-3.5" />
                      Saved Roles
                    </div>
                    <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-muted hover:bg-cream-2">
                      <Calendar className="w-3.5 h-3.5" />
                      Interviews
                    </div>
                  </nav>
                </div>

                <div className="p-2.5 rounded-lg bg-cream-2 border border-line text-[12px] text-muted">
                  <div className="font-medium text-ink">Active Tracker</div>
                  <div>3 in progress, 1 offer</div>
                </div>
              </div>

              {/* Main Content Area: Applications Table */}
              <div className="flex-1 p-4 sm:p-6 bg-white overflow-x-auto">
                {/* Search & Filter Toolbar */}
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 pb-4 mb-4 border-b border-line-soft">
                  <div className="flex items-center gap-2 w-full sm:w-auto">
                    <div className="relative w-full sm:w-[260px]">
                      <Search className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        readOnly
                        value="Search applications..."
                        className="w-full h-8 pl-8 pr-3 text-[12px] bg-cream-2 border border-line rounded-md text-muted outline-none cursor-default"
                      />
                    </div>
                    <button
                      type="button"
                      className="h-8 px-2.5 rounded-md border border-line bg-white text-[12px] text-muted inline-flex items-center gap-1.5 shrink-0"
                    >
                      <Filter className="w-3 h-3" />
                      <span>Filter</span>
                    </button>
                  </div>
                  <div className="text-[12px] text-muted font-body">
                    Showing 5 active applications
                  </div>
                </div>

                {/* Applications Table List */}
                <div className="divide-y divide-line-soft text-[13px] font-body">
                  {hero.demoApplications.map((app) => (
                    <div
                      key={app.id}
                      className="py-3 px-2 flex items-center justify-between gap-4 hover:bg-cream rounded-md transition-colors"
                    >
                      {/* Company & Role */}
                      <div className="flex items-center gap-3 min-w-[180px]">
                        <div
                          className="w-8 h-8 rounded-lg flex items-center justify-center text-white text-[12px] font-bold shrink-0"
                          style={{ backgroundColor: app.companyBg }}
                        >
                          {app.companyInitials}
                        </div>
                        <div>
                          <div className="font-medium text-ink leading-snug">
                            {app.title}
                          </div>
                          <div className="text-[12px] text-muted">
                            {app.company} · {app.type}
                          </div>
                        </div>
                      </div>

                      {/* Location (hidden on very small viewports) */}
                      <div className="hidden sm:block text-[12px] text-muted">
                        {app.location}
                      </div>

                      {/* Applied Date */}
                      <div className="hidden md:block text-[12px] text-muted">
                        {app.appliedDate}
                      </div>

                      {/* Status Badge */}
                      <div className="shrink-0 flex items-center gap-2">
                        {app.status === "Interview" && (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[12px] font-medium bg-warning-soft text-warning-deep">
                            <Clock className="w-3 h-3" />
                            {app.status}
                          </span>
                        )}
                        {app.status === "Offer" && (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[12px] font-medium bg-success-soft text-success-deep">
                            <CheckCircle2 className="w-3 h-3" />
                            {app.status}
                          </span>
                        )}
                        {app.status === "Applied" && (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[12px] font-medium bg-info-soft text-info-deep">
                            {app.status}
                          </span>
                        )}
                        {app.status === "Review" && (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[12px] font-medium bg-lilac-soft text-lilac-deep">
                            {app.status}
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Dashboard Footer Note */}
            <div className="px-4 py-2 bg-cream border-t border-line text-right">
              <span className="text-[12px] text-muted font-body italic">
                Illustrative preview interface with sample records
              </span>
            </div>
          </div>
        </div>

        {/* Plain facts about how the product behaves (each is enforced in code) */}
        <div className="mt-12 md:mt-16 w-full pt-6 border-t border-line-soft">
          <ul className="flex flex-col sm:flex-row flex-wrap items-center justify-center gap-x-10 gap-y-3 font-body text-[13.5px] text-muted">
            {hero.trustPoints.map((t) => (
              <li key={t} className="inline-flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-success shrink-0" />
                <span>{t}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
