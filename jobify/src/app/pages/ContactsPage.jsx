import React, { useEffect, useState } from "react";
import {
  Search,
  Building2,
  ExternalLink,
  Mail,
  PenLine,
  Users,
  ShieldCheck,
  CheckCircle2,
  Copy,
  Sparkles,
  MapPin,
  Briefcase,
  Layers,
} from "lucide-react";
import { contactService } from "../../services/contactService.js";
import { isLive } from "../../lib/apiClient.js";
import { useApp } from "../AppProvider.jsx";
import ComposeEmail from "../ComposeEmail.jsx";
import SectorSelector from "../../components/SectorSelector.jsx";
import {
  Avatar,
  Badge,
  Button,
  Dialog,
  EmptyState,
  Field,
  Input,
  PageHeader,
  Pagination,
  Select,
  Skeleton,
  Textarea,
} from "../ui.jsx";
import { cn } from "../../lib/utils.js";
import { fmtNumber } from "../../lib/format.js";

const PAGE_SIZE = 12;

const ATS_OPTIONS = [
  { value: "", label: "All ATS Platforms" },
  { value: "workday", label: "Workday" },
  { value: "taleo", label: "Oracle Taleo" },
  { value: "successfactors", label: "SAP SuccessFactors" },
  { value: "icims", label: "iCIMS" },
  { value: "smartrecruiters", label: "SmartRecruiters" },
  { value: "greenhouse", label: "Greenhouse" },
  { value: "lever", label: "Lever" },
  { value: "darwinbox", label: "Darwinbox" },
  { value: "keka", label: "Keka" },
];

export default function ContactsPage() {
  const { toast, credits, mode } = useApp();
  const live = isLive();

  // Search & Filters
  const [q, setQ] = useState("");
  const [dq, setDq] = useState("");
  const [sector, setSector] = useState("");
  const [atsPlatform, setAtsPlatform] = useState("");
  const [page, setPage] = useState(1);

  // Data states
  const [sectors, setSectors] = useState([]);
  const [data, setData] = useState(null);

  // Active drawer & modals
  const [selectedCompany, setSelectedCompany] = useState(null); // for contacts drawer
  const [companyContacts, setCompanyContacts] = useState(null);
  const [loadingContacts, setLoadingContacts] = useState(false);

  // Proactive Outreach Modal state
  const [outreachModal, setOutreachModal] = useState({
    open: false,
    company: null,
    contact: null,
  });
  const [pitchForm, setPitchForm] = useState({
    candidateName: "",
    targetRole: "",
    credentials: "",
    experienceYears: 4,
    keyAchievement: "",
    isHr: true,
  });
  const [generatedDraft, setGeneratedDraft] = useState(null);
  const [generatingDraft, setGeneratingDraft] = useState(false);

  // Email composer modal
  const [compose, setCompose] = useState(null);

  // Load sectors once
  useEffect(() => {
    contactService
      .getSectors(mode)
      .then((res) => {
        setSectors(Array.isArray(res) ? res : res?.sectors || []);
      })
      .catch(() => {});
  }, [mode]);

  // Debounce search query
  useEffect(() => {
    const t = setTimeout(() => setDq(q), 220);
    return () => clearTimeout(t);
  }, [q]);

  // Reset page when filter changes
  useEffect(() => {
    setPage(1);
  }, [dq, sector, atsPlatform]);

  // Fetch directory
  useEffect(() => {
    let cancelled = false;
    setData(null);
    contactService
      .getCompaniesDirectory({ q: dq, sector, atsPlatform, page, pageSize: PAGE_SIZE }, mode)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch(() => {
        if (!cancelled) {
          setData({ items: [], total: 0, page, pageSize: PAGE_SIZE });
          toast("Couldn't load company directory.", "error");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [dq, sector, atsPlatform, page, mode]);

  // Open contacts drawer
  const handleOpenContacts = async (company) => {
    setSelectedCompany(company);
    setLoadingContacts(true);
    setCompanyContacts(null);
    try {
      const res = await contactService.getCompanyContacts(
        { domain: company.domain, company: company.name, sector: company.sector },
        mode
      );
      setCompanyContacts(res);
    } catch {
      toast("Could not retrieve contacts for this company.", "error");
    } finally {
      setLoadingContacts(false);
    }
  };

  // Open proactive outreach modal
  const handleOpenOutreach = (company, contact = null) => {
    const isHrContact = contact ? contact.department?.toLowerCase() === "hr" : true;
    setPitchForm({
      candidateName: "",
      targetRole: company.key_roles?.[0] || "Specialist",
      credentials: "",
      experienceYears: "",
      keyAchievement: "",
      isHr: isHrContact,
    });
    setGeneratedDraft(null);
    setOutreachModal({ open: true, company, contact });
  };

  // Generate speculative pitch
  const handleGeneratePitch = async () => {
    if (!outreachModal.company) return;
    setGeneratingDraft(true);
    try {
      const res = await contactService.generateProactiveDraft(
        {
          candidateName: pitchForm.candidateName,
          targetRole: pitchForm.targetRole,
          targetSector: outreachModal.company.sector,
          companyName: outreachModal.company.name,
          recipientName: outreachModal.contact?.name || (pitchForm.isHr ? "HR Leadership" : "Operations Head"),
          recipientTitle: outreachModal.contact?.title || (pitchForm.isHr ? "Head of Talent Acquisition" : "Operations Director"),
          recipientEmail: outreachModal.contact?.email || "",
          isHr: pitchForm.isHr,
          experienceYears: Number(pitchForm.experienceYears),
          credentials: pitchForm.credentials,
          keyAchievement: pitchForm.keyAchievement,
        },
        mode
      );
      setGeneratedDraft(res);
      toast("Proactive outreach draft generated.");
    } catch {
      toast("Failed to generate outreach pitch. Please try again.", "error");
    } finally {
      setGeneratingDraft(false);
    }
  };

  const handleCopyDraft = (text) => {
    navigator.clipboard.writeText(text);
    toast("Draft copied to clipboard!");
  };

  return (
    <div className="min-h-full pb-12">
      <PageHeader
        icon={Building2}
        title="Non-tech employer directory"
        sub={
          <span className="text-small text-muted hidden md:inline">
            {live ? "Employer-published leadership and openings checked in India" : "Employer directory demo"}
          </span>
        }
      >
        <span className="text-caption text-muted tnum">{fmtNumber(credits)} credits</span>
      </PageHeader>

      {/* Filter and Sector Bar */}
      <div className="border-b border-line bg-white px-4 md:px-6 py-3 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[240px]">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-faint" aria-hidden="true" />
            <input
              aria-label="Search employers, roles, or domains"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search companies, domains, or key roles (e.g. Audit, Geotechnical, Quality)..."
              className="w-full h-10 rounded-lg border border-faint pl-9 pr-3 text-ui focus:outline-none focus:border-ink"
            />
          </div>
          <Select
            aria-label="ATS Platform"
            value={atsPlatform}
            onChange={(e) => setAtsPlatform(e.target.value)}
            className="w-[180px]"
          >
            {ATS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </Select>
        </div>

        {/* Sector Selector Buttons */}
        <SectorSelector
          sectors={sectors}
          selectedSector={sector}
          onSelectSector={(s) => setSector(s)}
        />
      </div>

      {/* Directory Grid */}
      <div className="max-w-[1200px] mx-auto p-4 md:p-6">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {!data &&
            Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-56 rounded-xl" />)}

          {data?.items.map((company) => (
            <article
              key={company.domain || company.name}
              className="rounded-xl border border-line bg-white p-4 flex flex-col justify-between hover:border-ink/40 transition-colors shadow-xs"
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <Avatar label={company.name[0]} seed={company.name} square size={40} />
                    <div className="min-w-0">
                      <h2 className="text-ui font-semibold truncate text-ink">{company.name}</h2>
                      <p className="text-caption text-muted flex items-center gap-1">
                        <MapPin className="w-3 h-3 shrink-0" />
                        <span className="truncate">{company.country === "IN" ? "India openings" : company.hq_location || "India / Global"}</span>
                      </p>
                    </div>
                  </div>
                  {company.ats_platform && company.ats_platform !== "unknown" && (
                    <Badge tone="info" className="uppercase text-[10px] tracking-wider shrink-0">
                      {company.ats_platform}
                    </Badge>
                  )}
                </div>

                <div className="mt-3 flex flex-wrap gap-1.5">
                  <Badge tone="neutral" className="text-caption">
                    {company.sub_sector || company.sector}
                  </Badge>
                </div>

                {/* Key Roles */}
                {company.key_roles && company.key_roles.length > 0 && (
                  <div className="mt-3">
                    <p className="text-[11px] font-medium text-muted uppercase tracking-wider mb-1">
                      Key Roles
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {company.key_roles.slice(0, 3).map((r) => (
                        <span
                          key={r}
                          className="inline-block text-[11px] bg-cream-2 text-ink-2 px-2 py-0.5 rounded-md"
                        >
                          {r}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Action Buttons */}
              <div className="mt-4 pt-3 border-t border-line-soft flex items-center justify-between gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleOpenContacts(company)}
                  className="flex-1 text-small"
                >
                  <Users className="w-3.5 h-3.5" />
                  View Contacts
                </Button>
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => handleOpenOutreach(company)}
                  className="flex-1 text-small"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Proactive Pitch
                </Button>
              </div>
            </article>
          ))}
        </div>

        {data && data.items.length === 0 && (
          <EmptyState
            icon={Building2}
            title="No employers found"
            text="Try adjusting your search keywords, sector, or ATS filter."
            action={
              <Button
                variant="outline"
                onClick={() => {
                  setQ("");
                  setSector("");
                  setAtsPlatform("");
                }}
              >
                Clear all filters
              </Button>
            }
          />
        )}

        {data && (
          <div className="flex justify-center mt-8">
            <Pagination
              page={page}
              total={data.total}
              pageSize={PAGE_SIZE}
              onChange={setPage}
            />
          </div>
        )}
      </div>

      {/* Decision-Makers Drawer */}
      <Dialog
        open={!!selectedCompany}
        onClose={() => setSelectedCompany(null)}
        title={selectedCompany ? `${selectedCompany.name} Decision-Makers` : "Contacts"}
        side
        width={480}
      >
        {selectedCompany && (
          <div className="space-y-4">
            <div className="rounded-lg bg-cream-2 p-3 text-caption text-ink-2">
              <p className="font-semibold text-ink">{selectedCompany.name}</p>
              <p className="text-muted">Domain: {selectedCompany.domain}</p>
              {selectedCompany.careers_url && (
                <a
                  href={selectedCompany.careers_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="inline-flex items-center gap-1 text-brand hover:underline mt-1 font-medium"
                >
                  <ExternalLink className="w-3 h-3" /> Visit Career Portal
                </a>
              )}
            </div>

            {selectedCompany.openings?.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-ui font-semibold text-ink">Openings checked on {selectedCompany.verified_on}</h3>
                {selectedCompany.openings.map((opening) => (
                  <a key={opening.source_id} href={opening.url} target="_blank" rel="noopener noreferrer"
                    className="block rounded-lg border border-line p-3 hover:border-brand">
                    <span className="block text-ui font-medium text-ink">{opening.title}</span>
                    <span className="text-caption text-muted">{opening.location}</span>
                  </a>
                ))}
              </div>
            )}

            <div className="flex items-center justify-between">
              <h3 className="text-ui font-semibold text-ink">Employer-published leadership</h3>
              <span className="text-caption text-muted">
                {companyContacts?.contacts?.length || 0} on file
              </span>
            </div>

            {loadingContacts && (
              <div className="space-y-3">
                <Skeleton className="h-20 rounded-lg" />
                <Skeleton className="h-20 rounded-lg" />
                <Skeleton className="h-20 rounded-lg" />
              </div>
            )}

            {!loadingContacts && companyContacts?.contacts?.length === 0 && (
              <div className="py-8 text-center text-muted text-small">
                Public leadership details are pending review for this employer.
                <div className="mt-3">
                  <Button
                    size="sm"
                    variant="primary"
                    onClick={() => {
                      const co = selectedCompany;
                      setSelectedCompany(null);
                      handleOpenOutreach(co);
                    }}
                  >
                    Draft Speculative Outreach
                  </Button>
                </div>
              </div>
            )}

            {!loadingContacts &&
              companyContacts?.contacts?.map((contact, idx) => (
                <div
                  key={contact.email || idx}
                  className="rounded-xl border border-line bg-white p-3.5 space-y-2 hover:border-ink/30 transition-all"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h4 className="text-ui font-semibold text-ink">{contact.name}</h4>
                      <p className="text-caption text-muted">{contact.title}</p>
                    </div>
                    <Badge
                      tone={contact.department?.toLowerCase() === "hr" ? "info" : "neutral"}
                      className="text-[11px]"
                    >
                      {contact.scope || contact.department}
                    </Badge>
                  </div>

                  <div className="flex items-center justify-between gap-2 text-caption pt-1 border-t border-line-soft">
                    {contact.source_url ? (
                      <a href={contact.source_url} target="_blank" rel="noopener noreferrer" className="text-brand hover:underline">
                        Employer source · {contact.checked_on}
                      </a>
                    ) : <span className="font-mono text-muted text-[11px] truncate">{contact.email}</span>}
                    {!!contact.confidence && (
                      <span className="text-[11px] text-brand font-medium">
                        {contact.confidence}% confidence
                      </span>
                    )}
                  </div>

                  {contact.email && <div className="pt-2 flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-7 text-caption flex-1"
                      onClick={() => {
                        const co = selectedCompany;
                        setSelectedCompany(null);
                        handleOpenOutreach(co, contact);
                      }}
                    >
                      <Sparkles className="w-3 h-3" />
                      Proactive Pitch
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 text-caption px-2"
                      onClick={() =>
                        setCompose({
                          initial: {
                            to: contact.email,
                            subject: `Exploring opportunities at ${selectedCompany.name}`,
                            body: `Hi ${contact.name},\n\n`,
                          },
                        })
                      }
                    >
                      <Mail className="w-3 h-3" />
                      Write
                    </Button>
                  </div>}
                </div>
              ))}
          </div>
        )}
      </Dialog>

      {/* Proactive Outreach Pitch Generator Modal */}
      <Dialog
        open={outreachModal.open}
        onClose={() => setOutreachModal({ open: false, company: null, contact: null })}
        title={`Proactive Outreach · ${outreachModal.company?.name || "Employer"}`}
        width={580}
        footer={
          <div className="flex items-center justify-between w-full">
            <Button
              variant="outline"
              onClick={() => setOutreachModal({ open: false, company: null, contact: null })}
            >
              Cancel
            </Button>
            {generatedDraft ? (
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  onClick={() => handleCopyDraft(`${generatedDraft.subjectLine}\n\n${generatedDraft.body}`)}
                >
                  <Copy className="w-3.5 h-3.5" />
                  Copy Text
                </Button>
                <Button
                  variant="primary"
                  onClick={() => {
                    const draft = generatedDraft;
                    const recipient = outreachModal.contact?.email || "";
                    setOutreachModal({ open: false, company: null, contact: null });
                    setCompose({
                      initial: {
                        to: recipient,
                        subject: draft.subjectLine,
                        body: draft.body,
                      },
                    });
                  }}
                >
                  <Mail className="w-3.5 h-3.5" />
                  Open in Composer
                </Button>
              </div>
            ) : (
              <Button variant="primary" disabled={generatingDraft} onClick={handleGeneratePitch}>
                <Sparkles className="w-3.5 h-3.5" />
                {generatingDraft ? "Composing Pitch..." : "Generate Custom Pitch"}
              </Button>
            )}
          </div>
        }
      >
        <div className="space-y-4">
          <div className="rounded-lg bg-cream-2 p-3 text-caption text-ink-2">
            <span className="font-semibold text-ink">Target Recipient: </span>
            {outreachModal.contact ? (
              <span>
                {outreachModal.contact.name} ({outreachModal.contact.title} ·{" "}
                {outreachModal.contact.email})
              </span>
            ) : (
              <span>General Talent Acquisition / Department Head ({outreachModal.company?.name})</span>
            )}
          </div>

          {!generatedDraft ? (
            <div className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Field label="Your Name">
                  <Input
                    value={pitchForm.candidateName}
                    onChange={(e) => setPitchForm({ ...pitchForm, candidateName: e.target.value })}
                    placeholder="Candidate Name"
                  />
                </Field>
                <Field label="Target Role / Function">
                  <Input
                    value={pitchForm.targetRole}
                    onChange={(e) => setPitchForm({ ...pitchForm, targetRole: e.target.value })}
                    placeholder="e.g. Site QA Engineer, Lead Auditor"
                  />
                </Field>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Field label="Years of Experience">
                  <Input
                    type="number"
                    min="0"
                    max="40"
                    value={pitchForm.experienceYears}
                    onChange={(e) =>
                      setPitchForm({ ...pitchForm, experienceYears: e.target.value })
                    }
                  />
                </Field>
                <Field label="Recipient Type">
                  <Select
                    value={pitchForm.isHr ? "hr" : "functional"}
                    onChange={(e) =>
                      setPitchForm({ ...pitchForm, isHr: e.target.value === "hr" })
                    }
                  >
                    <option value="hr">HR & Talent Acquisition</option>
                    <option value="functional">Functional Manager / Department Head</option>
                  </Select>
                </Field>
              </div>

              <Field
                label="Professional Certifications & Credentials"
                hint="e.g. CA, CS, NDT Level II, ISO 9001 Auditor, Six Sigma, Geotech PG"
              >
                <Input
                  value={pitchForm.credentials}
                  onChange={(e) => setPitchForm({ ...pitchForm, credentials: e.target.value })}
                  placeholder="e.g. NDT Level II / ISO 9001 Lead Auditor"
                />
              </Field>

              <Field
                label="Key Quantifiable Achievement"
                hint="A concrete proof point from your career demonstrating ROI or quality"
              >
                <Textarea
                  value={pitchForm.keyAchievement}
                  onChange={(e) => setPitchForm({ ...pitchForm, keyAchievement: e.target.value })}
                  placeholder="e.g. delivered 35km highway compaction testing with zero non-conformances across 18 months"
                  className="min-h-[70px]"
                />
              </Field>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-small font-semibold text-ink">Generated Outreach Pitch</span>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setGeneratedDraft(null)}
                  className="text-caption text-muted hover:text-ink"
                >
                  Edit Inputs
                </Button>
              </div>

              <Field label="Subject Line">
                <Input
                  value={generatedDraft.subjectLine}
                  onChange={(e) =>
                    setGeneratedDraft({ ...generatedDraft, subjectLine: e.target.value })
                  }
                />
              </Field>

              <Field label="Message Body">
                <Textarea
                  value={generatedDraft.body}
                  rows={8}
                  onChange={(e) =>
                    setGeneratedDraft({ ...generatedDraft, body: e.target.value })
                  }
                  className="font-mono text-small"
                />
              </Field>
            </div>
          )}
        </div>
      </Dialog>

      {/* Compose & Send Modal */}
      <ComposeEmail
        open={!!compose}
        onClose={() => setCompose(null)}
        initial={compose?.initial}
      />
    </div>
  );
}
