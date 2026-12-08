"""Proactive & Speculative Outreach Composer for Non-Tech Candidates.

Enables candidates to reach out directly to HR Managers, Talent Acquisition Leads,
and Senior Functional Department Heads even when NO ACTIVE JOB IS POSTED YET.

Drafts high-converting, professional speculative applications with:
1. Proof of domain competence (certifications: CA, Six Sigma, NDT, etc.)
2. Quantifiable business metrics (plant yield, distributor growth, dark store speed)
3. Non-intrusive value propositions requesting a 10-minute introductory conversation.

HARD RULE COMPLIANCE:
- Generates DRAFTS only for candidate inspection. Never auto-sends.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class ProactiveOutreachDraft:
    recipient_name: str
    recipient_title: str
    recipient_email: str
    company_name: str
    target_role: str
    target_sector: str
    subject_line: str
    body: str
    differentiator_highlight: str


SECTOR_PROACTIVE_TEMPLATES: Dict[str, Dict[str, str]] = {
    "fmcg_sales": {
        "hr_subject": "Proactive Application: {target_role} — {candidate_name} ({experience_years} YOE, FMCG Distribution)",
        "hr_body": (
            "Hi {recipient_name},\n\n"
            "I have been tracking {company_name}'s distribution and category expansion across India. "
            "Even if there is no active public requisition for a {target_role} at this immediate moment, "
            "I wanted to introduce my background for your upcoming hiring pipeline.\n\n"
            "Over the past {experience_years} years in FMCG / retail distribution, I have managed {key_achievement}.\n\n"
            "I have attached my updated résumé for your records. If {company_name} anticipates needs in "
            "sales or category operations in the coming quarters, I would welcome a brief 10-minute introductory conversation.\n\n"
            "Best regards,\n"
            "{candidate_name}\n"
            "{candidate_phone} | {candidate_linkedin}"
        ),
        "manager_subject": "Idea on driving channel productivity & territory growth for {company_name}",
        "manager_body": (
            "Hi {recipient_name},\n\n"
            "I have followed your team's work scaling {company_name}'s market reach. Reaching out directly "
            "as a fellow sales/commercial professional with {experience_years} years driving territory revenue.\n\n"
            "In my previous work, I specialized in {key_achievement}. Given the distribution dynamics in this sector, "
            "I would love to share a few observations on territory expansion and channel partner retention.\n\n"
            "Are you open to a brief 10-minute discussion sometime next week?\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
    },
    "quick_commerce": {
        "hr_subject": "Speculative Profile: {target_role} — Dark Store & Last-Mile Operations ({candidate_name})",
        "hr_body": (
            "Hi {recipient_name},\n\n"
            "I am reaching out regarding operations talent at {company_name}. With the rapid scale of quick-commerce "
            "hubs, I wanted to present my profile for {target_role} or dark-store / hub operations roles.\n\n"
            "My background covers {experience_years} years in fast-paced fulfillment, where I delivered {key_achievement}.\n\n"
            "I would be glad to connect briefly should your operations team be expanding hub or city capacity.\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
        "manager_subject": "Operations & Hub Efficiency — {candidate_name} for {company_name}",
        "manager_body": (
            "Hi {recipient_name},\n\n"
            "Managing dark store throughput and last-mile SLAs is high-stakes work, and I admire how {company_name} "
            "has maintained speed and reliability.\n\n"
            "With {experience_years} years managing hub operations, shrinkage control, and fleet turnarounds, "
            "I have consistently achieved {key_achievement}.\n\n"
            "I would welcome the opportunity to connect for 10 minutes to discuss operational best practices.\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
    },
    "bfsi": {
        "hr_subject": "Proactive Candidate Profile: {target_role} — {candidate_name} ({credentials})",
        "hr_body": (
            "Hi {recipient_name},\n\n"
            "I am writing to express my interest in joining {company_name}'s finance, audit, or credit team. "
            "As a {credentials} with {experience_years} years of institutional experience, I have focused on {key_achievement}.\n\n"
            "While you may not have an active public posting for a {target_role} today, I wanted to share my résumé "
            "for consideration as your teams plan upcoming fiscal and compliance requirements.\n\n"
            "Thank you for your time, and I look forward to connecting.\n\n"
            "Sincerely,\n"
            "{candidate_name}\n"
            "{credentials} | {candidate_phone}"
        ),
        "manager_subject": "Credit, Audit & Governance at {company_name} — {credentials} Intro",
        "manager_body": (
            "Hi {recipient_name},\n\n"
            "I have been closely following {company_name}'s portfolio growth and risk management standards.\n\n"
            "As a {credentials} with {experience_years} years specializing in {key_achievement}, "
            "I understand the operational rigor required in today's regulatory environment.\n\n"
            "If your team is evaluating additional bandwidth in credit analysis, internal audit, or FP&A, "
            "I would appreciate an introductory conversation.\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
    },
    "manufacturing": {
        "hr_subject": "Prospective Profile: {target_role} (Plant & Production Operations) — {candidate_name}",
        "hr_body": (
            "Hi {recipient_name},\n\n"
            "I am reaching out to share my profile for upcoming opportunities within {company_name}'s manufacturing "
            "and plant operations units.\n\n"
            "Over {experience_years} years in industrial production, I have driven {key_achievement}, with certifications in {credentials}.\n\n"
            "Please find my CV attached for your talent pipeline. I would be happy to discuss potential synergy when convenient.\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
        "manager_subject": "Plant Uptime & Operational Excellence at {company_name}",
        "manager_body": (
            "Hi {recipient_name},\n\n"
            "Reaching out directly to discuss plant efficiency and reliability engineering. "
            "With {experience_years} years overseeing shop-floor lines, preventive maintenance, and quality controls, "
            "I have spearheaded initiatives resulting in {key_achievement}.\n\n"
            "Would you be open to a brief chat regarding production challenges and operational benchmarks?\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
    },
    "construction_testing": {
        "hr_subject": "Candidate Profile: {target_role} (Site / Soil & Materials Testing) — {candidate_name}",
        "hr_body": (
            "Hi {recipient_name},\n\n"
            "I am writing to submit my profile for civil execution, lab technician, or materials testing roles at {company_name}.\n\n"
            "I bring {experience_years} years of hands-on experience in {key_achievement}, with expertise in standard test methods and BIS/ISO standards ({credentials}).\n\n"
            "Even without an active opening currently listed, I would welcome the chance to be considered for upcoming project sites.\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
        "manager_subject": "Site Quality & Materials Testing bandwidth for {company_name}'s projects",
        "manager_body": (
            "Hi {recipient_name},\n\n"
            "I know that maintaining strict quality control, soil testing accuracy, and site execution timelines "
            "is critical on {company_name}'s projects.\n\n"
            "With {experience_years} years of site engineering and geotechnical/material testing experience ({credentials}), "
            "I have overseen {key_achievement}.\n\n"
            "If your project requires dedicated site or testing capability, I would welcome the chance to speak briefly.\n\n"
            "Best regards,\n"
            "{candidate_name}"
        ),
    },
}


class ProactiveOutreachComposer:
    """Generates speculative outreach drafts for unposted non-tech opportunities."""

    def compose_draft(
        self,
        candidate_name: str,
        target_role: str,
        target_sector: str,
        company_name: str,
        recipient_name: str,
        recipient_title: str,
        recipient_email: str,
        is_hr: bool = True,
        experience_years: int = 3,
        credentials: str = "",
        key_achievement: str = "",
        candidate_phone: str = "",
        candidate_linkedin: str = "",
    ) -> ProactiveOutreachDraft:
        # Determine sector key
        sector_key = "bfsi"
        s_low = target_sector.lower()
        if any(k in s_low for k in ["fmcg", "sales", "retail"]):
            sector_key = "fmcg_sales"
        elif any(k in s_low for k in ["quick", "commerce", "logistics", "hub"]):
            sector_key = "quick_commerce"
        elif any(k in s_low for k in ["manufact", "auto", "steel", "plant"]):
            sector_key = "manufacturing"
        elif any(k in s_low for k in ["construct", "testing", "civil", "lab", "soil"]):
            sector_key = "construction_testing"

        tpl_set = SECTOR_PROACTIVE_TEMPLATES.get(sector_key, SECTOR_PROACTIVE_TEMPLATES["bfsi"])
        subject_tpl = tpl_set["hr_subject"] if is_hr else tpl_set["manager_subject"]
        body_tpl = tpl_set["hr_body"] if is_hr else tpl_set["manager_body"]

        cred_str = credentials or ("Chartered Accountant" if sector_key == "bfsi" else "Quality & Site Certified")
        achieve_str = key_achievement or "driving double-digit operational and commercial improvements"

        subs = {
            "candidate_name": candidate_name,
            "target_role": target_role,
            "company_name": company_name,
            "recipient_name": recipient_name,
            "experience_years": str(experience_years),
            "credentials": cred_str,
            "key_achievement": achieve_str,
            "candidate_phone": candidate_phone,
            "candidate_linkedin": candidate_linkedin,
        }

        subject = subject_tpl.format(**subs)
        body = body_tpl.format(**subs)

        return ProactiveOutreachDraft(
            recipient_name=recipient_name,
            recipient_title=recipient_title,
            recipient_email=recipient_email,
            company_name=company_name,
            target_role=target_role,
            target_sector=target_sector,
            subject_line=subject,
            body=body,
            differentiator_highlight=achieve_str,
        )
