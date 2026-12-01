import json
import logging
from typing import List

from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Call, Customer, FeedbackAnalysis, TranscriptTurn

logger = logging.getLogger(__name__)


class StructuredFeedbackSchema(BaseModel):
    sentiment: str = Field(description="One of: positive, neutral, negative, mixed")
    sentiment_score: float = Field(description="Score between -1.0 (very negative) and 1.0 (very positive)")
    short_summary: str
    liked: List[str] = Field(default_factory=list)
    disliked: List[str] = Field(default_factory=list)
    main_complaint: str = ""
    suggestions: List[str] = Field(default_factory=list)
    topics: List[str] = Field(default_factory=list)
    urgency_level: str = Field(description="One of: low, medium, high, critical")
    needs_human_followup: bool
    recommended_action: str


def _deterministic_fallback_analysis(turns: List[TranscriptTurn], call: Call) -> StructuredFeedbackSchema:
    caller_text = " ".join(t.text for t in turns if t.speaker == "caller").strip()
    lower = caller_text.lower()

    pos_words = ["good", "great", "helpful", "nice", "polite", "happy", "satisfied", "achha", "badhiya", "thanks"]
    neg_words = [
        "wait", "waiting", "late", "delay", "rude", "bad", "problem", "issue",
        "complaint", "refund", "cancel", "angry", "worst", "expensive", "slow",
    ]
    pos_hits = [w for w in pos_words if w in lower]
    neg_hits = [w for w in neg_words if w in lower]

    if pos_hits and neg_hits:
        sentiment = "mixed"
        score = 0.0
    elif neg_hits:
        sentiment = "negative"
        score = -0.6
    elif pos_hits:
        sentiment = "positive"
        score = 0.7
    else:
        sentiment = "neutral"
        score = 0.0

    needs_followup = bool(neg_hits) or call.escalation_requested
    main_complaint = ""
    if "wait" in lower or "delay" in lower:
        main_complaint = "Long waiting time / delay reported by customer"
    elif neg_hits:
        main_complaint = f"Customer reported concern ({', '.join(neg_hits[:3])})"

    return StructuredFeedbackSchema(
        sentiment=sentiment,
        sentiment_score=score,
        short_summary=call.summary_short or (caller_text[:220] if caller_text else "Call completed without captured transcript."),
        liked=["Service quality"] if pos_hits else [],
        disliked=[main_complaint] if main_complaint else [],
        main_complaint=main_complaint,
        suggestions=["Reduce customer waiting time"] if "wait" in lower else [],
        topics=list({*(pos_hits[:2]), *(neg_hits[:2])}) or [call.call_purpose],
        urgency_level="high" if call.escalation_requested or len(neg_hits) >= 2 else ("medium" if neg_hits else "low"),
        needs_human_followup=needs_followup,
        recommended_action="Assign human team follow-up call" if needs_followup else "No immediate action required",
    )


async def analyze_call_feedback(db: Session, call_id: str) -> FeedbackAnalysis | None:
    """Analyze a completed call transcript with Gemini Flash structured outputs and store FeedbackAnalysis."""
    settings = get_settings()
    call = db.get(Call, call_id)
    if not call:
        return None

    existing = db.scalar(select(FeedbackAnalysis).where(FeedbackAnalysis.call_id == call_id))
    if existing:
        return existing

    turns = db.scalars(
        select(TranscriptTurn)
        .where(TranscriptTurn.call_id == call_id)
        .order_by(TranscriptTurn.timestamp_ms.asc())
    ).all()

    if not turns:
        return None

    transcript_text = "\n".join(f"{t.speaker.upper()}: {t.text}" for t in turns)
    model_used = "deterministic-fallback"
    parsed: StructuredFeedbackSchema

    if settings.gemini_api_key:
        try:
            client = genai.Client(api_key=settings.gemini_api_key)
            prompt = (
                "Analyze this customer phone call transcript from an Indian business.\n"
                "Extract nuanced, honest feedback. If the customer praised one part and criticized another "
                "(e.g. good service but 40 min waiting time), set sentiment to 'mixed', list what they liked, "
                "what they disliked, the main complaint, concrete improvement suggestions, topics, urgency, "
                "and whether a human needs to follow up.\n\n"
                f"Call Direction: {call.direction}\n"
                f"Call Purpose: {call.call_purpose}\n\n"
                f"Transcript:\n{transcript_text}"
            )
            resp = client.models.generate_content(
                model=settings.gemini_analysis_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=StructuredFeedbackSchema,
                    temperature=0.1,
                ),
            )
            parsed = StructuredFeedbackSchema.model_validate_json(resp.text)
            model_used = settings.gemini_analysis_model
        except Exception as exc:
            logger.warning("Gemini feedback extraction failed, using fallback: %s", exc)
            parsed = _deterministic_fallback_analysis(turns, call)
    else:
        parsed = _deterministic_fallback_analysis(turns, call)

    sentiment = parsed.sentiment.lower().strip()
    if sentiment not in {"positive", "neutral", "negative", "mixed"}:
        sentiment = "neutral"

    urgency = parsed.urgency_level.lower().strip()
    if urgency not in {"low", "medium", "high", "critical"}:
        urgency = "medium"

    feedback = FeedbackAnalysis(
        call_id=call.id,
        business_id=call.business_id,
        customer_id=call.customer_id,
        sentiment=sentiment,
        sentiment_score=max(-1.0, min(1.0, float(parsed.sentiment_score))),
        short_summary=parsed.short_summary,
        liked_json=parsed.liked,
        disliked_json=parsed.disliked,
        main_complaint=parsed.main_complaint,
        suggestions_json=parsed.suggestions,
        topics_json=parsed.topics,
        urgency_level=urgency,
        needs_human_followup=parsed.needs_human_followup,
        recommended_action=parsed.recommended_action,
        analyzed_by_model=model_used,
        raw_json=json.loads(parsed.model_dump_json()),
        is_demo=call.is_demo,
    )
    db.add(feedback)

    if not call.summary_short:
        call.summary_short = parsed.short_summary
    if parsed.needs_human_followup and call.human_followup_status == "none":
        call.human_followup_status = "open"
    if parsed.needs_human_followup and call.customer_id:
        cust = db.get(Customer, call.customer_id)
        if cust and cust.followup_status == "none":
            cust.followup_status = "pending"

    db.commit()
    db.refresh(feedback)
    return feedback
