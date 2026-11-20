"""How-to, troubleshooting and tip passages for the help assistant.

Rules for editing this file (a wrong answer here is a wrong answer to a paying customer):
  * Only describe what the shipped product does. When a behaviour changes, change the passage in the same commit.
  * No prices, credit costs, plan limits or policy numbers here. Those come from `facts.json` (generated from the
    website's own data files), so there is exactly one place to change them.
  * No promises the product doesn't keep (no "guaranteed interviews", no "we apply for you", no refunds).
  * Each passage stands alone: retrieval returns single passages, so say the product area in the text itself.
  * `link` is an in-app path the answer may show; the output guard rejects any other link.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Guide:
    id: str
    title: str
    text: str
    link: str | None = None


GUIDES: tuple[Guide, ...] = (
    Guide(
        "start-first-steps", "Getting started with Jingalala",
        "After you sign in with Google, Jingalala asks two short questions: the roles you want, then your work modes "
        "(remote, hybrid, on-site) and locations, and you accept the Terms and Privacy Policy. A new account with a "
        "verified Google email starts with welcome AI credits, given once per email address, so you can use the real "
        "product right away; when they run out, you pick a plan. Jingalala has no free plan. To look around without an "
        "account, open the demo workspace: it uses sample data. Start on the Jobs page.",
        "/app/jobs"),
    Guide(
        "jobs-filters", "Finding jobs: search, filters and sorting",
        "The Jobs page lists roles collected from public job feeds and employer career pages. Filter by work mode, job "
        "type, country, skills and minimum salary, limit the maximum years of experience, switch on 'match only' to hide "
        "weak matches, and sort by best match or newest. Scroll to load more. Click a job to open its details, including "
        "the requirements and why it matches you. 'Copy job link' in the details gives a link that opens the same job.",
        "/app/jobs"),
    Guide(
        "jobs-match-score", "What the match percentage means",
        "The match percentage compares a job with the profile you save on the Jobs page: your skills, target roles, years "
        "of experience and location. It is calculated by fixed rules, not by an AI, and the job details list the reasons "
        "and the skills you share with the posting. It shows 0 or a dash until you save a profile with at least some skills "
        "or target roles. If every job shows no match, open your profile on the Jobs page and add your skills and the roles "
        "you want.",
        "/app/jobs"),
    Guide(
        "jobs-mark-applied", "Marking a job as applied",
        "Marking a job as applied only records it in Jingalala and adds a card to your application board. Jingalala never "
        "submits an application to the employer for you. You apply on the employer's own site or by email, and you decide "
        "where to apply.",
        "/app/applications"),
    Guide(
        "applications-board", "The application board",
        "The Applications page is a board with five stages: Applied, Interview, Offer, Rejected and Ghosted. Cards that "
        "get no reply for 30 days move to Ghosted automatically. On each card you can keep notes, interview dates and "
        "offer details such as salary and reply deadline. You can also add a card yourself for a job you found elsewhere.",
        "/app/applications"),
    Guide(
        "applications-inbox", "Your Jingalala inbox and automatic card updates",
        "Every account has its own Jingalala email address, shown on the Applications page. If you use that address when you "
        "apply, replies from the company land in your Jingalala inbox and move the matching card forward. Mail only moves "
        "a card when it matches one of your own applications, and email only ever moves a card forward, never back. Open the "
        "Inbox button on the Applications page to read the messages.",
        "/app/applications"),
    Guide(
        "applications-inbox-troubleshooting", "A reply is missing from my inbox or my card did not move",
        "A card moves only when the reply matches one of your own applications, so first check that you used your Jingalala "
        "address on that application. Replies sent to your personal email are not seen by Jingalala. "
        "You can always move a card yourself by changing its stage. If the reply should have arrived and did not, contact "
        "support with the company name and roughly when you applied.",
        "/support"),
    Guide(
        "email-write-send", "Writing and sending an email to a company or founder",
        "Write email opens a draft with the address filled in. You choose how it leaves: Send from my Gmail (after you connect "
        "Gmail), Open in Gmail, or Copy. Nothing is ever sent unless you press Send yourself. Emails sent from your own Gmail "
        "go from your own address, not from Jingalala, and there is a daily sending limit to protect your account. "
        "Founder email addresses on file are not verified, so check them before you send.",
        "/app/founders"),
    Guide(
        "gmail-connection", "Connecting and disconnecting Gmail",
        "Connecting Gmail is optional and only for sending. In the Write email window, 'Connect Gmail to send' lets Jingalala "
        "send an email you wrote from your own Gmail, only when you click Send. Jingalala does not read your Gmail: replies "
        "reach you through your Jingalala inbox address on the Applications page. You can disconnect in the app at any time. "
        "If Google shows a warning screen or Connect Gmail is not available to you yet, use Open in Gmail or Copy instead.",
        "/privacy"),
    Guide(
        "resume-profile", "Your resume profile",
        "The Resume page keeps one structured profile (summary, experience, projects, skills, education) that every tailored "
        "resume is built from. You can upload your resume, paste its text, or import the data export ZIP that LinkedIn lets "
        "you download. Uploading reads your resume into the profile and keeps only what the file says. The first successful "
        "read of an uploaded resume is free. You can edit any field yourself at no cost, and edits can be undone. The "
        "original file is not kept.",
        "/app/resume"),
    Guide(
        "resume-tailor", "Tailoring your resume to one job",
        "Tailoring starts from a job: open the job's resume view from its details on the Jobs page. The result is a resume for that single posting, "
        "built only from your profile. Every line it writes is checked against your profile, so it does not add skills, "
        "numbers, employers or degrees you do not have. A line that fails the check is put back to your own wording. Review "
        "the result, edit anything, ask the AI to revise it, and download it as a PDF using your browser's print dialog.",
        "/app/resume"),
    Guide(
        "resume-ats", "ATS keyword pointers",
        "For any job, the ATS view shows which keywords from the posting your resume already covers and which are missing, "
        "with an estimated score and simple tips. This part is instant and costs no credits. You can also ask for "
        "line-by-line pointers: suggested rewrites of your own resume lines for that job, which cost credits. Each suggestion "
        "can be marked applied or dismissed. Suggestions never invent facts, and any number is left as a placeholder for you "
        "to fill in with your real figure.",
        "/app/resume"),
    Guide(
        "interview-prep", "Preparing for an interview with the Interview Coach",
        "Open Interview prep in the menu, or press Prepare on an application or Prepare for interview on a job. The coach "
        "reads the posting and your resume and gives you the questions you are most likely to be asked, what each one is "
        "testing, the line on your own resume that answers it, your strongest stories with prompts to recall the details, "
        "honest answers for requirements you do not meet yet, and questions to ask the interviewer. Then practise: type or "
        "dictate an answer and get a score for structure, relevance, specific details, your own actions, length and filler "
        "words, three fixes and a stronger version of your answer. The stronger version only uses what you said and what is "
        "on your resume; words in [brackets] are for you to fill in with real details. The prep pack and each scored answer "
        "cost credits, and credits come back if the AI fails.",
        "/app/interview"),
    Guide(
        "resume-busy", "The resume tool says it is busy or I am in a queue",
        "Resume runs wait for a limited number of workers. If the queue is too long you will see a 'busy' message with a "
        "countdown, and you are not charged. Try again when the countdown ends. If you are already in line you will see your "
        "position. A run that fails or times out gets its credits restored automatically. At most two of your runs can be "
        "active at once.",
        "/app/resume"),
    Guide(
        "founders-directory", "The founders directory",
        "The Founders page lists companies with their founders' names and roles. Filter by search, country, industry, or "
        "'hiring only' (companies that have an open role in the job list). The list never shows email addresses. To see the "
        "contact details on file for a company, unlock it once, which uses credits, and it stays unlocked. A company with no "
        "founders on file shows 'Founders not on file yet' and cannot be unlocked. Emails come from public sources and are "
        "not verified.",
        "/app/founders"),
    Guide(
        "portfolio", "The portfolio builder",
        "The Portfolio page builds a simple portfolio from your profile. You keep a draft that saves as you type, then publish "
        "it under a username of 3 to 24 lowercase letters, numbers or hyphens (not starting or ending with a hyphen). "
        "Publishing saves a snapshot of the draft, so later edits do not change what is published until you publish again. "
        "Regenerate fills only empty fields and adds missing items from your profile without overwriting your edits. "
        "Unpublishing keeps your username reserved for you.",
        "/app/portfolio"),
    Guide(
        "credits-how", "How credits work",
        "Credits pay for AI actions. The cost of an action is shown before you spend it, and the server decides the cost. "
        "Your balance refreshes after each action. If an AI task fails, times out, or produces nothing, the credits are "
        "restored automatically. Your plan adds its monthly credit allowance. Reading and editing your own profile, browsing "
        "jobs and using the application board do not use credits.",
        "/pricing#credits"),
    Guide(
        "billing-plan-not-active", "I paid but my plan is not active",
        "After a payment is confirmed, your plan switches on and your credits are added, usually within a few minutes. Wait a "
        "few minutes and refresh the page or sign out and back in. Check your email for the payment receipt. If the plan is "
        "still not active after that, email support with the email on your account and the payment receipt.",
        "/support"),
    Guide(
        "billing-checkout", "Choosing a plan and checking out",
        "Pick Basic or Pro and monthly or yearly on the Plans page. Payment is handled by the payment partner on a secure "
        "hosted page, and Jingalala never sees your card details. Before paying you must tick that you accept that all "
        "payments are final and non-refundable. Each account can have one subscription at a time. Taxes are added at checkout.",
        "/plans"),
    Guide(
        "billing-stop-charges", "How to stop being charged or stop my plan renewing",
        "To stop being charged, cancel your subscription. You can cancel any time in the payment customer portal, or by "
        "emailing support. Cancelling stops future charges but does not refund what you have already paid. Deleting your "
        "account does not cancel a subscription, so cancel first.",
        "/refund#how-to-cancel"),
    Guide(
        "account-delete", "Deleting your account",
        "You can delete your account from the account menu. You confirm by typing your account email. Deleting removes your "
        "data from Jingalala. It does not cancel a paid subscription, so cancel the subscription first or you will keep being "
        "charged. Deleted data cannot be recovered.",
        "/privacy"),
    Guide(
        "account-sign-in", "Signing in",
        "Sign in with Google from the sign-in page. If sign-in fails, check that pop-ups are not blocked, try a private window, "
        "and make sure you use the same Google account you used before. If you still cannot get in, contact support.",
        "/signin"),
    Guide(
        "tips-getting-the-most", "Tips for getting the most out of Jingalala",
        "Fill in your profile skills and target roles first, because the match percentage and job sorting depend on them. "
        "Use 'match only' to focus on strong matches. Look at the free ATS keyword view before spending credits on a "
        "tailored resume. Review every line of a tailored resume and make it sound like you. Use your Jingalala address when "
        "you apply so replies move your cards, and keep notes on each card for interviews and offers.",
        "/app/jobs"),
    Guide(
        "assistant-scope", "What this help assistant can and cannot do",
        "This assistant answers questions about using Jingalala: features, pricing and credits, billing, your account, "
        "troubleshooting and tips. It cannot see your account, change anything, apply for jobs, send emails, give career, legal "
        "or financial advice, or answer questions about other topics. For anything about your own account or a payment, email "
        "support.",
        "/support"),
)
