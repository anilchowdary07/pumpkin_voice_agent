import io
from typing import List
from zoneinfo import ZoneInfo

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from app.models import Call

IST = ZoneInfo("Asia/Kolkata")


def build_feedback_excel_report(business_name: str, calls: List[Call]) -> bytes:
    """Generate a multi-sheet styled Excel (.xlsx) report for calls and feedback intelligence."""
    wb = openpyxl.Workbook()

    # Sheet 1: Feedback & Call Details
    ws = wb.active
    ws.title = "Call & Feedback Report"

    headers = [
        "Call ID",
        "Date (IST)",
        "Direction",
        "Purpose",
        "Customer Name",
        "Customer Phone",
        "Status",
        "Duration (sec)",
        "Sentiment",
        "Summary",
        "What Customer Liked",
        "What Customer Disliked",
        "Main Complaint",
        "Improvement Suggestions",
        "Topics",
        "Urgency",
        "Human Follow-up Needed",
        "Recommended Next Action",
        "Est. Cost (INR)",
        "Demo Data",
    ]

    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for call in calls:
        fb = call.feedback
        dt_ist = call.created_at.astimezone(IST).strftime("%Y-%m-%d %H:%M IST") if call.created_at else ""
        ws.append(
            [
                call.id[:8],
                dt_ist,
                call.direction.title(),
                call.call_purpose.replace("_", " ").title(),
                call.customer.full_name if call.customer else "Unknown",
                call.customer.phone_e164 if call.customer else (call.from_number or call.to_number),
                call.status.replace("_", " ").title(),
                call.duration_seconds,
                fb.sentiment.title() if fb else "Pending",
                (fb.short_summary if fb else call.summary_short) or "",
                ", ".join(fb.liked_json) if fb else "",
                ", ".join(fb.disliked_json) if fb else "",
                fb.main_complaint if fb else "",
                ", ".join(fb.suggestions_json) if fb else "",
                ", ".join(fb.topics_json) if fb else "",
                fb.urgency_level.title() if fb else "",
                "Yes" if (fb and fb.needs_human_followup) or call.escalation_requested else "No",
                fb.recommended_action if fb else "",
                round(call.total_cost_inr, 2),
                "DEMO" if call.is_demo else "Real",
            ]
        )

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 42)

    # Sheet 2: Executive Summary
    ws2 = wb.create_sheet("Summary")
    ws2.append(["Business", business_name])
    ws2.append(["Total Calls Exported", len(calls)])
    ws2.append(["Inbound Calls", sum(1 for c in calls if c.direction == "inbound")])
    ws2.append(["Outbound Calls", sum(1 for c in calls if c.direction == "outbound")])
    ws2.append(["Feedbacks Analyzed", sum(1 for c in calls if c.feedback is not None)])
    ws2.append(["Positive", sum(1 for c in calls if c.feedback and c.feedback.sentiment == "positive")])
    ws2.append(["Mixed", sum(1 for c in calls if c.feedback and c.feedback.sentiment == "mixed")])
    ws2.append(["Neutral", sum(1 for c in calls if c.feedback and c.feedback.sentiment == "neutral")])
    ws2.append(["Negative", sum(1 for c in calls if c.feedback and c.feedback.sentiment == "negative")])
    ws2.append(["Total Est. Cost (INR)", round(sum(c.total_cost_inr for c in calls), 2)])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
