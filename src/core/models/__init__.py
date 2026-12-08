"""Every database table, one module per feature. Import from here (or the old path `src.models`, an alias).

  base          Base, fit_to_columns
  accounts      User, CreditTransaction, PaymentEvent, WelcomeGrant, UserOnboarding
  jobs          Job, UserJob, CatalogRefreshRun, CompanyLogo
  applications  Application, Contact
  candidate     CandidateProfile, CandidateExperience, CandidateProject
  resume        ResumeProfile, TailoredResume, ResumeReview, ResumeTask, Resume
  founders      VCFirm, PortfolioCompany, CompanyFounder, FounderUnlock, SavedFounderCompany, StartupsGalleryCompanyRecord
  mail          MailboxAccount, GmailSendAccount, OutreachSend, InboundRecruiterMessage
  portfolio     Portfolio, CandidateKnowledgeChunk, PortfolioChatLog
  chat          ChatConversation, ChatMessage
  rag           RagChunk, RagQuery
  referrals     ReferralCode, Referral
  interview     InterviewPrep, InterviewAnswer
  network       NetworkPerson, NetworkSource, NetworkEvidence, NetworkIdentity, NetworkTag, NetworkPreference, ApplicationReferralEvent
  legacy        OutreachRecord, ProcessingResult, PipelineMetric, XOAuthToken, DiscoveredEmailCache, TargetCompanyRecord, OutreachFunnelEvent, TelegramConnector, TelegramPushAlertLog

Importing this package imports every module, so all tables are on Base.metadata. A new table goes in the
module for its feature (or a new one, added here); a model defined outside this package must be listed in
src/core/model_registry.py, or Alembic autogenerate will offer to drop its table."""

from .base import Base, fit_to_columns
from .accounts import User, CreditTransaction, PaymentEvent, WelcomeGrant, UserOnboarding
from .jobs import Job, UserJob, CatalogRefreshRun, CompanyLogo
from .applications import Application, Contact
from .candidate import CandidateProfile, CandidateExperience, CandidateProject
from .resume import ResumeProfile, TailoredResume, ResumeReview, ResumeTask, Resume
from .founders import VCFirm, PortfolioCompany, CompanyFounder, FounderUnlock, SavedFounderCompany, StartupsGalleryCompanyRecord
from .mail import MailboxAccount, GmailSendAccount, OutreachSend, InboundRecruiterMessage
from .portfolio import Portfolio, CandidateKnowledgeChunk, PortfolioChatLog
from .chat import ChatConversation, ChatMessage
from .rag import RagChunk, RagQuery
from .referrals import ReferralCode, Referral
from .interview import InterviewPrep, InterviewAnswer
from .network import NetworkPerson, NetworkSource, NetworkEvidence, NetworkIdentity, NetworkTag, NetworkPreference, ApplicationReferralEvent
from .nontech import Sector, CompanyRegistry, HiringContact
from .legacy import OutreachRecord, ProcessingResult, PipelineMetric, XOAuthToken, DiscoveredEmailCache, TargetCompanyRecord, OutreachFunnelEvent, TelegramConnector, TelegramPushAlertLog

__all__ = [
    "Base",
    "fit_to_columns",
    "User",
    "CreditTransaction",
    "PaymentEvent",
    "WelcomeGrant",
    "UserOnboarding",
    "Job",
    "UserJob",
    "CatalogRefreshRun",
    "CompanyLogo",
    "Application",
    "Contact",
    "CandidateProfile",
    "CandidateExperience",
    "CandidateProject",
    "ResumeProfile",
    "TailoredResume",
    "ResumeReview",
    "ResumeTask",
    "Resume",
    "VCFirm",
    "PortfolioCompany",
    "CompanyFounder",
    "FounderUnlock",
    "SavedFounderCompany",
    "StartupsGalleryCompanyRecord",
    "MailboxAccount",
    "GmailSendAccount",
    "OutreachSend",
    "InboundRecruiterMessage",
    "Portfolio",
    "CandidateKnowledgeChunk",
    "PortfolioChatLog",
    "ChatConversation",
    "ChatMessage",
    "RagChunk",
    "RagQuery",
    "ReferralCode",
    "Referral",
    "InterviewPrep",
    "InterviewAnswer",
    "NetworkPerson",
    "NetworkSource",
    "NetworkEvidence",
    "NetworkIdentity",
    "ApplicationReferralEvent",
    "NetworkTag",
    "NetworkPreference",
    "Sector",
    "CompanyRegistry",
    "HiringContact",
    "OutreachRecord",
    "ProcessingResult",
    "PipelineMetric",
    "XOAuthToken",
    "DiscoveredEmailCache",
    "TargetCompanyRecord",
    "OutreachFunnelEvent",
    "TelegramConnector",
    "TelegramPushAlertLog",
]
