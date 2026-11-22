"""Private Network directory and its source observations."""

from unicodedata import normalize

from sqlalchemy import JSON, Column, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import validates

from .base import Base


def fold_contact_search(value: str | None) -> str:
    """Normalize canonically equivalent Unicode and fold case independently of database collation."""
    return normalize("NFC", normalize("NFC", (value or "").strip()).casefold())


class NetworkCompanyAlias(Base):
    __tablename__ = "network_company_aliases"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    first_name = Column(String(255), nullable=False)
    second_name = Column(String(255), nullable=False)
    first_key = Column(Text, nullable=False)
    second_key = Column(Text, nullable=False)


class NetworkImportSession(Base):
    __tablename__ = "network_import_sessions"

    id = Column(String(32), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    manifest = Column(JSON, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class NetworkImportBatch(Base):
    __tablename__ = "network_import_batches"

    session_id = Column(String(32), ForeignKey("network_import_sessions.id", ondelete="CASCADE"), primary_key=True)
    batch_index = Column(Integer, primary_key=True)
    digest = Column(String(64), nullable=False)
    row_count = Column(Integer, nullable=False)
    byte_count = Column(Integer, nullable=False)
    rows = Column(JSON, nullable=False)


class NetworkPerson(Base):
    __tablename__ = "network_people"
    __table_args__ = (UniqueConstraint("user_id", "id", name="uq_network_people_owner_id"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    company = Column(String(255))
    title = Column(String(255))
    search_name = Column(Text, nullable=False, server_default="")
    search_company = Column(Text, nullable=False, server_default="")
    search_title = Column(Text, nullable=False, server_default="")

    @validates("name", "company", "title")
    def _sync_search_text(self, field: str, value: str | None) -> str | None:
        setattr(self, f"search_{field}", fold_contact_search(value))
        return value


class NetworkSource(Base):
    __tablename__ = "network_sources"
    __table_args__ = (UniqueConstraint("user_id", "id", name="uq_network_sources_owner_id"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    provider = Column(String(32), nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class NetworkImportReceipt(Base):
    __tablename__ = "network_import_receipts"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "source_id"], ["network_sources.user_id", "network_sources.id"],
                             name="fk_network_import_receipt_source", ondelete="CASCADE"),
    )

    session_id = Column(String(32), primary_key=True)
    user_id = Column(Integer, nullable=False)
    source_id = Column(Integer, nullable=False)
    preview_version = Column(String(64), nullable=False)
    result = Column(JSON, nullable=False)


class NetworkEvidence(Base):
    __tablename__ = "network_evidence"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "person_id"], ["network_people.user_id", "network_people.id"],
                             name="fk_network_evidence_person", ondelete="CASCADE"),
        ForeignKeyConstraint(["user_id", "source_id"], ["network_sources.user_id", "network_sources.id"],
                             name="fk_network_evidence_source", ondelete="CASCADE"),
        UniqueConstraint("user_id", "id", name="uq_network_evidence_owner_id"),
        UniqueConstraint("user_id", "source_id", "source_key", name="uq_network_evidence_source_key"),
        Index("ix_network_evidence_owner_person", "user_id", "person_id"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    person_id = Column(Integer, nullable=False)
    source_id = Column(Integer, nullable=False)
    source_key = Column(String(128), nullable=False)
    kind = Column(String(32), nullable=False)
    name = Column(String(255), nullable=False)
    company = Column(String(255))
    title = Column(String(255))
    profile_url = Column(String(512))
    observed_at = Column(DateTime)
    imported_at = Column(DateTime, nullable=False, server_default=func.now())


class NetworkIdentity(Base):
    """An evidence-backed key claim. Multiple observations may support the same key."""

    __tablename__ = "network_identities"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "evidence_id"], ["network_evidence.user_id", "network_evidence.id"],
                             name="fk_network_identity_evidence", ondelete="CASCADE"),
        UniqueConstraint("user_id", "evidence_id", "kind", "value", name="uq_network_identity_claim"),
        Index("ix_network_identity_key", "user_id", "kind", "value"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    evidence_id = Column(Integer, nullable=False)
    kind = Column(String(32), nullable=False)
    value = Column(String(512), nullable=False)
