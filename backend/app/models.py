from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    industry: Mapped[str] = mapped_column(String(100), default="General Business")
    description: Mapped[str] = mapped_column(Text, default="")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    operating_hours_json: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {
            "mon_sat": "09:30-19:30 IST",
            "sunday": "Closed",
        },
    )
    services_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    faqs_json: Mapped[List[Dict[str, str]]] = mapped_column(JSON, default=list)
    daily_call_limit: Mapped[int] = mapped_column(Integer, default=200)
    max_concurrent_calls: Mapped[int] = mapped_column(Integer, default=5)
    recording_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    transcript_retention_days: Mapped[int] = mapped_column(Integer, default=90)
    dlt_entity_id: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ai_config: Mapped[Optional["BusinessAIConfig"]] = relationship(
        back_populates="business", uselist=False, cascade="all, delete-orphan"
    )
    users: Mapped[List["User"]] = relationship(back_populates="business", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="owner")  # owner, admin, operator, viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    business: Mapped["Business"] = relationship(back_populates="users")


class BusinessAIConfig(Base):
    __tablename__ = "business_ai_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, index=True
    )
    agent_name: Mapped[str] = mapped_column(String(80), default="Ananya")
    voice_name: Mapped[str] = mapped_column(String(40), default="Kore")
    primary_language: Mapped[str] = mapped_column(String(16), default="en-IN")
    supported_languages_json: Mapped[List[str]] = mapped_column(
        JSON, default=lambda: ["en-IN", "hi-IN"]
    )
    code_switching_mode: Mapped[str] = mapped_column(
        String(32), default="auto_match_caller"
    )  # auto_match_caller, hinglish_friendly, strict_primary
    personality_style: Mapped[str] = mapped_column(
        Text, default="Warm, polite, concise, natural Indian business representative"
    )
    greeting_template: Mapped[str] = mapped_column(
        Text,
        default="Namaste! Thank you for calling {business_name}. I am {agent_name}, your AI assistant. How may I help you today?",
    )
    call_objectives_json: Mapped[List[str]] = mapped_column(
        JSON,
        default=lambda: [
            "Answer enquiries accurately using approved business knowledge",
            "Collect customer callback details when needed",
            "Escalate complaints or complex billing issues to a human agent",
        ],
    )
    conversation_instructions: Mapped[str] = mapped_column(
        Text,
        default="Speak clearly in short conversational sentences. Never invent prices, timings, or booking confirmations. If unsure, offer to connect with our human team.",
    )
    escalation_rules: Mapped[str] = mapped_column(
        Text,
        default="Escalate immediately if caller asks for a human manager, reports urgent safety/billing issues, or remains frustrated after two attempts.",
    )
    allowed_actions_json: Mapped[List[str]] = mapped_column(
        JSON,
        default=lambda: [
            "lookup_business_info",
            "capture_customer_details",
            "schedule_callback_request",
            "escalate_to_human",
        ],
    )
    max_silence_seconds: Mapped[int] = mapped_column(Integer, default=12)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    business: Mapped["Business"] = relationship(back_populates="ai_config")


class PhoneNumber(Base):
    __tablename__ = "phone_numbers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="exotel")  # exotel, plivo, vobiz
    phone_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(80), default="Primary India Line")
    number_series: Mapped[str] = mapped_column(String(16), default="1600")  # standard, 1600, 1601, 140
    purpose: Mapped[str] = mapped_column(String(32), default="both")  # inbound, service_outbound, promotional_outbound, both
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("business_id", "phone_e164", name="uq_business_customer_phone"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone_e164: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(200), default="")
    preferred_language: Mapped[str] = mapped_column(String(16), default="en-IN")
    city: Mapped[str] = mapped_column(String(80), default="")
    tags_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    consent_status: Mapped[str] = mapped_column(String(24), default="pending")  # opted_in, pending, opted_out
    consent_source: Mapped[str] = mapped_column(String(120), default="manual")
    consent_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    dnd_status: Mapped[str] = mapped_column(String(24), default="unknown")  # unknown, registered_dnd, non_dnd
    last_called_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    followup_status: Mapped[str] = mapped_column(String(24), default="none")  # none, pending, completed
    notes: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    call_purpose: Mapped[str] = mapped_column(String(48), default="feedback")
    call_category: Mapped[str] = mapped_column(String(24), default="service")  # service, promotional
    instructions_override: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="active")  # draft, active, paused, completed
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Call(Base):
    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    campaign_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # inbound, outbound
    call_purpose: Mapped[str] = mapped_column(String(64), default="customer_support")
    call_category: Mapped[str] = mapped_column(String(24), default="service")  # service, promotional
    custom_instructions: Mapped[str] = mapped_column(Text, default="")
    provider: Mapped[str] = mapped_column(String(32), default="exotel")
    provider_call_sid: Mapped[str] = mapped_column(String(128), default="", index=True)
    from_number: Mapped[str] = mapped_column(String(32), default="")
    to_number: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    answered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    recording_saved: Mapped[bool] = mapped_column(Boolean, default=False)
    escalation_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    escalation_reason: Mapped[str] = mapped_column(Text, default="")
    human_followup_status: Mapped[str] = mapped_column(String(24), default="none")  # none, open, resolved
    summary_short: Mapped[str] = mapped_column(Text, default="")
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    parent_call_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    gemini_tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    gemini_tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    estimated_ai_cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_telecom_cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    total_cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    customer: Mapped[Optional["Customer"]] = relationship()
    turns: Mapped[List["TranscriptTurn"]] = relationship(
        back_populates="call", cascade="all, delete-orphan", order_by="TranscriptTurn.timestamp_ms"
    )
    feedback: Mapped[Optional["FeedbackAnalysis"]] = relationship(
        back_populates="call", uselist=False, cascade="all, delete-orphan"
    )


class TranscriptTurn(Base):
    __tablename__ = "transcript_turns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    speaker: Mapped[str] = mapped_column(String(24), nullable=False)  # caller, agent, system
    text: Mapped[str] = mapped_column(Text, nullable=False)
    language_detected: Mapped[str] = mapped_column(String(16), default="")
    timestamp_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    call: Mapped["Call"] = relationship(back_populates="turns")


class FeedbackAnalysis(Base):
    __tablename__ = "feedback_analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    call_id: Mapped[str] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), unique=True, index=True
    )
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    sentiment: Mapped[str] = mapped_column(String(24), default="neutral", index=True)  # positive, neutral, negative, mixed
    sentiment_score: Mapped[float] = mapped_column(Float, default=0.0)
    short_summary: Mapped[str] = mapped_column(Text, default="")
    liked_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    disliked_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    main_complaint: Mapped[str] = mapped_column(Text, default="")
    suggestions_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    topics_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    urgency_level: Mapped[str] = mapped_column(String(24), default="low")  # low, medium, high, critical
    needs_human_followup: Mapped[bool] = mapped_column(Boolean, default=False)
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    analyzed_by_model: Mapped[str] = mapped_column(String(80), default="")
    raw_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    call: Mapped["Call"] = relationship(back_populates="feedback")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    call_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    actor_type: Mapped[str] = mapped_column(String(24), default="system")  # user, ai_tool, system, carrier
    actor_id: Mapped[str] = mapped_column(String(64), default="")
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    details_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="success")  # success, denied, failed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BackgroundJob(Base):
    __tablename__ = "background_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    job_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
