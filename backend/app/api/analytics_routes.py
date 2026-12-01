from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import get_current_user
from app.database import get_db
from app.intelligence.excel_export import build_feedback_excel_report
from app.models import Business, Call, FeedbackAnalysis, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])
IST = ZoneInfo("Asia/Kolkata")


@router.get("/feedback")
def get_feedback_analytics(
    include_demo: bool = Query(default=True),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = (
        select(FeedbackAnalysis)
        .where(FeedbackAnalysis.business_id == current_user.business_id)
        .order_by(FeedbackAnalysis.created_at.asc())
    )
    if not include_demo:
        stmt = stmt.where(FeedbackAnalysis.is_demo.is_(False))

    if date_from:
        dt_from = datetime.fromisoformat(date_from)
        stmt = stmt.where(FeedbackAnalysis.created_at >= dt_from)
    if date_to:
        dt_to = datetime.fromisoformat(date_to)
        stmt = stmt.where(FeedbackAnalysis.created_at <= dt_to)

    items = db.scalars(stmt).all()

    sentiment_counts = {"positive": 0, "mixed": 0, "neutral": 0, "negative": 0}
    complaints_counter: Counter[str] = Counter()
    suggestions_counter: Counter[str] = Counter()
    topics_counter: Counter[str] = Counter()
    daily_trends: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"date": "", "positive": 0, "mixed": 0, "neutral": 0, "negative": 0, "total": 0}
    )

    for fb in items:
        s = fb.sentiment if fb.sentiment in sentiment_counts else "neutral"
        sentiment_counts[s] += 1
        if fb.main_complaint and fb.main_complaint.strip():
            complaints_counter[fb.main_complaint.strip()] += 1
        for sug in fb.suggestions_json or []:
            if sug and sug.strip():
                suggestions_counter[sug.strip()] += 1
        for topic in fb.topics_json or []:
            if topic and topic.strip():
                topics_counter[topic.strip()] += 1

        day_key = fb.created_at.astimezone(IST).strftime("%Y-%m-%d")
        daily_trends[day_key]["date"] = day_key
        daily_trends[day_key][s] += 1
        daily_trends[day_key]["total"] += 1

    return {
        "total_feedbacks": len(items),
        "sentiment_breakdown": sentiment_counts,
        "top_complaints": [{"label": k, "count": v} for k, v in complaints_counter.most_common(10)],
        "top_suggestions": [{"label": k, "count": v} for k, v in suggestions_counter.most_common(10)],
        "top_topics": [{"label": k, "count": v} for k, v in topics_counter.most_common(10)],
        "daily_trends": list(daily_trends.values()),
        "recent_items": [
            {
                "id": fb.id,
                "call_id": fb.call_id,
                "sentiment": fb.sentiment,
                "short_summary": fb.short_summary,
                "liked": fb.liked_json,
                "disliked": fb.disliked_json,
                "main_complaint": fb.main_complaint,
                "suggestions": fb.suggestions_json,
                "topics": fb.topics_json,
                "urgency_level": fb.urgency_level,
                "needs_human_followup": fb.needs_human_followup,
                "recommended_action": fb.recommended_action,
                "is_demo": fb.is_demo,
                "created_at": fb.created_at.isoformat(),
            }
            for fb in reversed(items[-25:])
        ],
    }


@router.get("/report.xlsx")
def download_excel_report(
    include_demo: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.get(Business, current_user.business_id)
    stmt = (
        select(Call)
        .options(selectinload(Call.customer), selectinload(Call.feedback))
        .where(Call.business_id == current_user.business_id)
        .order_by(Call.created_at.desc())
    )
    if not include_demo:
        stmt = stmt.where(Call.is_demo.is_(False))
    calls: List[Call] = list(db.scalars(stmt).all())

    xlsx_bytes = build_feedback_excel_report(business.name if business else "Business", calls)
    filename = f"vaanidesk_feedback_report_{datetime.now(IST).strftime('%Y%m%d_%H%M')}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
