from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.db import Base
from app.security import decrypt, encrypt

ROLES = ("admin", "clinician", "front_desk", "interface")


def now() -> datetime:
    return datetime.now(UTC)


class Encrypted(TypeDecorator[str]):
    """Text that is encrypted before it reaches the database and decrypted on the way out."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: object) -> str | None:
        return None if value is None else encrypt(value)

    def process_result_value(self, value: str | None, dialect: object) -> str | None:
        return None if value is None else decrypt(value)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditEntry(Base):
    """Who touched which record. It holds ids and actions, never patient details."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))
    resource: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(10))  # ok, denied or not_found
    ip: Mapped[str | None] = mapped_column(String(45))


class PatientContact(Base):
    """Phone numbers stay here, encrypted. The FHIR server only gets demographics."""

    __tablename__ = "patient_contacts"

    fhir_patient_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    phone: Mapped[str] = mapped_column(Encrypted)


class IntakeNote(Base):
    __tablename__ = "intake_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    fhir_patient_id: Mapped[str] = mapped_column(String(64), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Encrypted)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SmartPending(Base):
    """A SMART sign-in that has been started and not yet finished. Used once, then deleted."""

    __tablename__ = "smart_pending"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    verifier: Mapped[str] = mapped_column(String(128))  # the PKCE secret for this attempt
    iss: Mapped[str] = mapped_column(String(255))
    token_endpoint: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SmartSession(Base):
    """What a finished SMART sign-in leaves behind. The EHR's token stays here, off the browser."""

    __tablename__ = "smart_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    iss: Mapped[str] = mapped_column(String(255))
    access_token: Mapped[str] = mapped_column(Encrypted)
    patient_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Hl7Message(Base):
    """Message control ids already handled, so a message sent twice is applied once."""

    __tablename__ = "hl7_messages"

    control_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event: Mapped[str] = mapped_column(String(8))
    patient_id: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
