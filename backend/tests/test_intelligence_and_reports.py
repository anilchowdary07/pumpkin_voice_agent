import io

import openpyxl
import pytest

from app.intelligence.analyzer import analyze_call_feedback
from app.models import Business, Call, Customer, TranscriptTurn


@pytest.mark.asyncio
async def test_mixed_sentiment_feedback_and_excel_export(client, db_session):
    reg = client.post(
        "/api/auth/register",
        json={
            "business_name": "Metro Diagnostics Pune",
            "industry": "Healthcare",
            "full_name": "Pooja",
            "email": "pooja@metro.in",
            "password": "Password@123",
        },
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    biz_id = reg["user"]["business_id"]

    cust = Customer(
        business_id=biz_id,
        full_name="Rajesh Kulkarni",
        phone_e164="+919823012345",
        consent_status="opted_in",
    )
    db_session.add(cust)
    db_session.flush()

    call = Call(
        business_id=biz_id,
        customer_id=cust.id,
        direction="outbound",
        call_purpose="feedback",
        status="completed",
        duration_seconds=110,
        total_cost_inr=3.80,
    )
    db_session.add(call)
    db_session.flush()

    db_session.add_all(
        [
            TranscriptTurn(
                call_id=call.id,
                business_id=biz_id,
                speaker="agent",
                text="How was your visit today?",
                timestamp_ms=1000,
            ),
            TranscriptTurn(
                call_id=call.id,
                business_id=biz_id,
                speaker="caller",
                text="The service was good, but I had to wait for almost 40 minutes.",
                timestamp_ms=4500,
            ),
        ]
    )
    db_session.commit()

    fb = await analyze_call_feedback(db_session, call.id)
    assert fb is not None
    assert fb.sentiment == "mixed"
    assert "wait" in fb.main_complaint.lower()
    assert fb.needs_human_followup is True

    analytics = client.get("/api/analytics/feedback", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["sentiment_breakdown"]["mixed"] == 1

    # Download Excel report
    xlsx_resp = client.get("/api/analytics/report.xlsx", headers=headers)
    assert xlsx_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_resp.content))
    assert "Call & Feedback Report" in wb.sheetnames
    assert "Summary" in wb.sheetnames

    # Test explicit demo load & clear
    load_res = client.post("/api/demo/load", headers=headers)
    assert load_res.status_code == 200
    overview_with_demo = client.get("/api/calls/overview", headers=headers).json()
    assert overview_with_demo["has_demo_data"] is True

    clear_res = client.delete("/api/demo/clear", headers=headers)
    assert clear_res.status_code == 200
    overview_clean = client.get("/api/calls/overview", headers=headers).json()
    assert overview_clean["has_demo_data"] is False
