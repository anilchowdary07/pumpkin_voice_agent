from datetime import datetime, timezone
import io

import openpyxl

from app.workers.compliance import check_ist_calling_window, normalize_indian_phone


def _auth_headers(client):
    res = client.post(
        "/api/auth/register",
        json={
            "business_name": "Kaveri Clinics",
            "industry": "Healthcare",
            "full_name": "Meera",
            "email": "meera@kaveri.in",
            "password": "Password@123",
        },
    ).json()
    return {"Authorization": f"Bearer {res['access_token']}"}


def test_indian_phone_normalization():
    assert normalize_indian_phone("9876543210") == "+919876543210"
    assert normalize_indian_phone("09876543210") == "+919876543210"
    assert normalize_indian_phone("+91 98765-43210") == "+919876543210"


def test_ist_window_check(monkeypatch):
    monkeypatch.setenv("INDIA_OUTBOUND_START_HOUR_IST", "9")
    monkeypatch.setenv("INDIA_OUTBOUND_END_HOUR_IST", "20")
    from app.config import get_settings

    get_settings.cache_clear()
    # 04:30 UTC == 10:00 IST (allowed)
    assert check_ist_calling_window(datetime(2026, 12, 1, 4, 30, tzinfo=timezone.utc)).eligible is True
    # 17:00 UTC == 22:30 IST (blocked)
    assert check_ist_calling_window(datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)).eligible is False
    get_settings.cache_clear()


def test_csv_and_xlsx_import_and_outbound_guardrails(client):
    headers = _auth_headers(client)

    # Upload CSV
    csv_body = (
        "full_name,phone,consent_status,dnd_status,preferred_language,city\n"
        "Vikram Joshi,9820011223,opted_in,non_dnd,hi-IN,Pune\n"
        "Sneha Iyer,9845098765,opted_in,registered_dnd,ta-IN,Chennai\n"
        "Arjun Rao,9988776655,opted_out,non_dnd,kn-IN,Bengaluru\n"
        "Bad Row,12345,opted_in,non_dnd,en-IN,Delhi\n"
    ).encode("utf-8")

    imp = client.post(
        "/api/customers/import",
        headers=headers,
        files={"file": ("customers.csv", csv_body, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["created"] == 3
    assert imp.json()["total_errors"] == 1

    # Also test Excel (.xlsx) import
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["full_name", "phone", "consent_status", "city"])
    ws.append(["Neha Kapoor", "+919810011223", "opted_in", "Delhi"])
    buf = io.BytesIO()
    wb.save(buf)
    imp_xlsx = client.post(
        "/api/customers/import",
        headers=headers,
        files={"file": ("customers.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp_xlsx.status_code == 200
    assert imp_xlsx.json()["created"] == 1

    customers = client.get("/api/customers", headers=headers).json()
    by_name = {c["full_name"]: c for c in customers}

    # Promotional batch: Vikram (opted_in, non_dnd) passes if no 140 restriction or fails DND for Sneha & opted_out for Arjun
    promo_resp = client.post(
        "/api/calls/outbound/initiate",
        headers=headers,
        json={
            "customer_ids": [by_name["Vikram Joshi"]["id"], by_name["Sneha Iyer"]["id"], by_name["Arjun Rao"]["id"]],
            "campaign_name": "Festive Offer",
            "call_purpose": "custom",
            "call_category": "promotional",
        },
    )
    assert promo_resp.status_code == 202
    data = promo_resp.json()
    assert data["queued_count"] == 1
    assert data["rejected_count"] == 2

    # Duplicate cooldown blocks calling Vikram again immediately
    dup_resp = client.post(
        "/api/calls/outbound/initiate",
        headers=headers,
        json={
            "customer_ids": [by_name["Vikram Joshi"]["id"]],
            "campaign_name": "Feedback",
            "call_purpose": "feedback",
            "call_category": "service",
        },
    )
    assert dup_resp.status_code == 202
    assert dup_resp.json()["queued_count"] == 0
    assert dup_resp.json()["rejected_count"] == 1
