import { api, isLive } from "../lib/apiClient.js";
import { readStore, writeStore, wait } from "../lib/storage.js";

/**
 * Interview Coach. Backend: src/jobify/interview (router.py).
 *   overview()                          -> { items: [{ jobId, title, company, interviewStage, prepared, questions, readiness }], costs }
 *   get(jobId)                          -> { status: none|queued|running|done|failed, job, pack?, attempts, readiness, usable, task, costs }
 *   prepare(jobId, regenerate)          -> same as get (the prep pack is a paid, queued run; poll get() until done)
 *   practice(jobId, questionId, answer) -> { feedback, creditsCharged, restored, error, attempts, readiness }
 *   attempt(jobId, answerId)            -> { id, questionId, answer, feedback, at }
 * /demo or no API: a fictional prep pack and a simplified, labelled score; the API is never called.
 */
const COSTS = { prep: 10, answer: 2 };

const DEMO_PACK = {
  version: 1,
  demo: true,
  job: { title: "Customer Success Manager", company: "Northwind (sample)" },
  requirements: [
    { text: "Experience managing customer accounts", shown: true, proof: [{ line: 0, text: "Handled about 60 customer calls and chats a day for broadband plans", where: "Brightline Telecom role" }] },
    { text: "Experience with Salesforce or HubSpot", shown: true, skill: "Salesforce", proof: [] },
    { text: "Comfortable presenting to senior stakeholders", shown: false, proof: [] },
  ],
  questions: [
    { id: "q1", kind: "role", text: "Walk me through how you keep a large group of customers happy at the same time.", requirement: "Experience managing customer accounts",
      checks: "Whether you can prioritise and stay organised across many accounts.", tip: "Name your system (a queue, a daily routine) and one number that shows it works.",
      proof: [{ line: 0, text: "Handled about 60 customer calls and chats a day for broadband plans", where: "Brightline Telecom role" }] },
    { id: "q2", kind: "behavioral", text: "Tell me about a time you turned an unhappy customer into a loyal one.", requirement: null,
      checks: "Empathy, ownership and follow-through when things go wrong.", tip: "Use one specific customer. Say what you did, step by step, and how it ended.",
      proof: [{ line: 1, text: "Kept a 4.7 out of 5 customer satisfaction score over 2024", where: "Brightline Telecom role" }] },
    { id: "q3", kind: "motivation", text: "Why do you want to move from support into customer success here?", requirement: null,
      checks: "Real interest in the proactive side of the work, not just a title change.", tip: "Connect something you enjoyed in support to what this role does every day.", proof: [] },
    { id: "q4", kind: "situational", text: "A key account says they won't renew because they don't see the value. What do you do?", requirement: null,
      checks: "Structured thinking under pressure and a focus on the customer's goals.", tip: "Listen first, find the real reason, then agree a short plan with a date.", proof: [] },
  ],
  stories: [
    { id: "s1", line: 1, where: "Brightline Telecom role", text: "Kept a 4.7 out of 5 customer satisfaction score over 2024", hasResult: true,
      prompts: ["Which customer conversation are you proudest of?", "What did you do differently from others on the team?", "How was the score measured?"], usedFor: ["q2"] },
    { id: "s2", line: 2, where: "Brightline Telecom role", text: "Trained 5 new joiners on the billing dispute process", hasResult: true,
      prompts: ["Why did the new joiners need this training?", "How did you run the sessions?", "What changed for them afterwards?"], usedFor: [] },
  ],
  gaps: [{ requirement: "Comfortable presenting to senior stakeholders", answer: "I haven't presented to senior leaders yet. The closest I've done is training new joiners, and I'd prepare short, clear updates and ask for feedback early." }],
  askThem: ["What does success look like in the first 90 days?", "How does the team spot an account at risk before it's too late?", "How do customer success and product work together on feedback?"],
  checklist: [
    "Re-read the posting and say, in one sentence each, why you want this role and why you fit it.",
    "Pick your three strongest stories below and practise each out loud until it takes under two minutes.",
    "Look at the company's own website and recent news so you can mention one specific thing you noticed.",
    "Prepare two questions from the list at the end and write them down.",
    "Check the time zone, the link or address, and test your camera and microphone if it's online.",
    "Have your resume, a glass of water and a notepad ready; join or arrive five minutes early.",
  ],
  stats: { requirements: 3, shown: 2, lines: 3, retrieval: "demo" },
};

/** A rough, labelled demo score (the real one is computed on the server from six parts). */
function demoFeedback(answer) {
  const words = (answer.match(/[A-Za-z][A-Za-z'-]*/g) || []).length;
  const has = (rx) => rx.test(answer);
  const star = { situation: has(/\b(when|at the time|in my|we were|there was)\b/i), task: has(/\b(i needed to|i had to|my (goal|task|job) was)\b/i),
    action: has(/\bi\s+\w+ed\b/i), result: has(/(\d|\bresult|\bso that\b|\bin the end\b)/i) };
  const structure = Math.round((Object.values(star).filter(Boolean).length / 4) * 100);
  const length = words >= 120 && words <= 300 ? 100 : Math.max(0, Math.round(100 * (words < 120 ? words / 120 : 1 - (words - 300) / 300)));
  const overall = Math.round(structure * 0.6 + length * 0.4);
  return { overall, words, seconds: Math.round(words / 2.4), star, missing: Object.keys(star).filter((k) => !star[k]), fillers: 0, numbers: 0,
    scores: { structure, relevance: 60, specificity: 50, ownership: 80, length, filler: 100 },
    strengths: ["Demo: real strengths come from the AI coach in your workspace."],
    fixes: ["Demo: open your own workspace to get three specific fixes for your answer."],
    improved: "", placeholders: [], improvedWithheld: false, demo: true };
}

const mock = {
  async overview() {
    await wait(150);
    return { items: [{ jobId: "demo-1", title: DEMO_PACK.job.title, company: DEMO_PACK.job.company, interviewStage: true, prepared: true, questions: 4,
      readiness: readStore("interview:demo:readiness", 0) }], costs: COSTS };
  },
  async get(jobId) {
    await wait(150);
    const attempts = readStore("interview:demo:attempts", {});
    return { jobId, status: "done", job: DEMO_PACK.job, pack: DEMO_PACK, attempts, readiness: readStore("interview:demo:readiness", 0), usable: true, task: null, costs: COSTS };
  },
  async prepare(jobId) { return mock.get(jobId); },
  async practice(jobId, questionId, answer) {
    await wait(700);
    const feedback = demoFeedback(answer);
    const attempts = readStore("interview:demo:attempts", {});
    attempts[questionId] = [{ id: Date.now(), score: feedback.overall, at: new Date().toISOString() }, ...(attempts[questionId] || [])].slice(0, 5);
    writeStore("interview:demo:attempts", attempts);
    const best = DEMO_PACK.questions.map((q) => Math.max(0, ...(attempts[q.id] || []).map((a) => a.score)));
    const readiness = Math.round(best.reduce((a, b) => a + b, 0) / best.length);
    writeStore("interview:demo:readiness", readiness);
    return { feedback, creditsCharged: 0, restored: false, error: null, attempts, readiness };
  },
  async attempt() { throw new Error("Earlier answers are kept in your own workspace, not the demo."); },
};

const enc = (id) => encodeURIComponent(id);
const live = {
  overview: () => api("/me/interviews"),
  get: (jobId) => api(`/jobs/${enc(jobId)}/interview`),
  prepare: (jobId, regenerate) => api(`/jobs/${enc(jobId)}/interview`, { method: "POST", query: regenerate ? { regenerate: true } : undefined, timeout: 30000 }),
  practice: (jobId, questionId, answer) => api(`/jobs/${enc(jobId)}/interview/answers`, { method: "POST", body: { questionId, answer }, timeout: 60000 }),
  attempt: (jobId, answerId) => api(`/jobs/${enc(jobId)}/interview/answers/${enc(answerId)}`),
};

const impl = () => (isLive() ? live : mock);

export const interviewService = {
  costs: COSTS,
  overview: () => impl().overview(),
  get: (jobId) => impl().get(jobId),
  prepare: (jobId, regenerate = false) => impl().prepare(jobId, regenerate),
  practice: (jobId, questionId, answer) => impl().practice(jobId, questionId, answer),
  attempt: (jobId, answerId) => impl().attempt(jobId, answerId),
};
