from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=160)
    industry: str = Field(default="Healthcare / Clinic", max_length=100)
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    business_id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class TeamUserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["admin", "operator", "viewer"] = "operator"


class BusinessUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    industry: Optional[str] = None
    description: Optional[str] = None
    operating_hours_json: Optional[Dict[str, Any]] = None
    services_json: Optional[List[Dict[str, Any]]] = None
    faqs_json: Optional[List[Dict[str, str]]] = None
    daily_call_limit: Optional[int] = Field(default=None, ge=1, le=50000)
    max_concurrent_calls: Optional[int] = Field(default=None, ge=1, le=100)
    recording_enabled: Optional[bool] = None
    transcript_retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    dlt_entity_id: Optional[str] = None


class BusinessOut(BaseModel):
    id: str
    name: str
    industry: str
    description: str
    timezone: str
    operating_hours_json: Dict[str, Any]
    services_json: List[Dict[str, Any]]
    faqs_json: List[Dict[str, str]]
    daily_call_limit: int
    max_concurrent_calls: int
    recording_enabled: bool
    transcript_retention_days: int
    dlt_entity_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AIConfigUpdate(BaseModel):
    agent_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    voice_name: Optional[str] = Field(default=None, max_length=40)
    primary_language: Optional[str] = Field(default=None, max_length=16)
    supported_languages_json: Optional[List[str]] = None
    code_switching_mode: Optional[Literal["auto_match_caller", "hinglish_friendly", "strict_primary"]] = None
    personality_style: Optional[str] = None
    greeting_template: Optional[str] = None
    call_objectives_json: Optional[List[str]] = None
    conversation_instructions: Optional[str] = None
    escalation_rules: Optional[str] = None
    allowed_actions_json: Optional[List[str]] = None
    max_silence_seconds: Optional[int] = Field(default=None, ge=4, le=60)


class AIConfigOut(BaseModel):
    id: str
    business_id: str
    agent_name: str
    voice_name: str
    primary_language: str
    supported_languages_json: List[str]
    code_switching_mode: str
    personality_style: str
    greeting_template: str
    call_objectives_json: List[str]
    conversation_instructions: str
    escalation_rules: str
    allowed_actions_json: List[str]
    max_silence_seconds: int
    updated_at: datetime

    model_config = {"from_attributes": True}


class PhoneNumberCreate(BaseModel):
    provider: Literal["exotel", "plivo", "vobiz"] = "exotel"
    phone_number: str = Field(..., min_length=8, max_length=24)
    label: str = Field(default="Primary India Line", max_length=80)
    number_series: Literal["standard", "1600", "1601", "140"] = "1600"
    purpose: Literal["inbound", "service_outbound", "promotional_outbound", "both"] = "both"


class PhoneNumberOut(BaseModel):
    id: str
    business_id: str
    provider: str
    phone_number: str
    label: str
    number_series: str
    purpose: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class CustomerCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    phone: str = Field(..., min_length=10, max_length=24)
    email: str = ""
    preferred_language: str = "en-IN"
    city: str = ""
    tags_json: List[str] = Field(default_factory=list)
    consent_status: Literal["opted_in", "pending", "opted_out"] = "pending"
    consent_source: str = "manual"
    dnd_status: Literal["unknown", "registered_dnd", "non_dnd"] = "unknown"
    notes: str = ""


class CustomerUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, min_length=10, max_length=24)
    email: Optional[str] = None
    preferred_language: Optional[str] = None
    city: Optional[str] = None
    tags_json: Optional[List[str]] = None
    consent_status: Optional[Literal["opted_in", "pending", "opted_out"]] = None
    consent_source: Optional[str] = None
    dnd_status: Optional[Literal["unknown", "registered_dnd", "non_dnd"]] = None
    followup_status: Optional[Literal["none", "pending", "completed"]] = None
    notes: Optional[str] = None


class CustomerOut(BaseModel):
    id: str
    business_id: str
    full_name: str
    phone_e164: str
    email: str
    preferred_language: str
    city: str
    tags_json: List[str]
    consent_status: str
    consent_source: str
    consent_updated_at: Optional[datetime]
    dnd_status: str
    last_called_at: Optional[datetime]
    followup_status: str
    notes: str
    is_demo: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class OutboundCallBatchRequest(BaseModel):
    customer_ids: List[str] = Field(..., min_length=1, max_length=500)
    campaign_name: str = Field(default="Customer Feedback Call", min_length=2, max_length=160)
    call_purpose: Literal["feedback", "appointment_confirmation", "reminder", "follow_up", "custom"] = "feedback"
    call_category: Literal["service", "promotional"] = "service"
    provider: Optional[Literal["exotel", "plivo", "vobiz"]] = None
    custom_instructions: str = ""
    scheduled_at: Optional[datetime] = None


class TranscriptTurnOut(BaseModel):
    id: str
    speaker: str
    text: str
    language_detected: str
    timestamp_ms: int
    created_at: datetime

    model_config = {"from_attributes": True}


class FeedbackAnalysisOut(BaseModel):
    id: str
    call_id: str
    sentiment: str
    sentiment_score: float
    short_summary: str
    liked_json: List[str]
    disliked_json: List[str]
    main_complaint: str
    suggestions_json: List[str]
    topics_json: List[str]
    urgency_level: str
    needs_human_followup: bool
    recommended_action: str
    analyzed_by_model: str
    is_demo: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class CallOut(BaseModel):
    id: str
    business_id: str
    customer_id: Optional[str]
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    campaign_id: Optional[str]
    direction: str
    call_purpose: str
    call_category: str
    provider: str
    provider_call_sid: str
    from_number: str
    to_number: str
    status: str
    started_at: Optional[datetime]
    answered_at: Optional[datetime]
    ended_at: Optional[datetime]
    duration_seconds: int
    recording_saved: bool
    escalation_requested: bool
    escalation_reason: str
    human_followup_status: str
    summary_short: str
    attempt_number: int
    estimated_ai_cost_inr: float
    estimated_telecom_cost_inr: float
    total_cost_inr: float
    error_message: str
    is_demo: bool
    created_at: datetime


class CallDetailOut(CallOut):
    custom_instructions: str
    gemini_tokens_in: int
    gemini_tokens_out: int
    turns: List[TranscriptTurnOut] = Field(default_factory=list)
    feedback: Optional[FeedbackAnalysisOut] = None


class OverviewStatsOut(BaseModel):
    total_inbound_calls: int
    total_outbound_calls: int
    completed_calls: int
    missed_calls: int
    failed_calls: int
    avg_duration_seconds: float
    feedback_collected: int
    complaints_identified: int
    calls_requiring_human_attention: int
    total_estimated_cost_inr: float
    has_demo_data: bool
