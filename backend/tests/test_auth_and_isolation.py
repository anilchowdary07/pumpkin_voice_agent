def _register(client, business_name: str, email: str, full_name: str = "Owner User"):
    resp = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "industry": "Healthcare",
            "full_name": full_name,
            "email": email,
            "password": "Password@123",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_tenant_isolation_and_rbac(client):
    biz_a = _register(client, "Apollo Dental Bengaluru", "owner.a@example.in")
    biz_b = _register(client, "Max Care Mumbai", "owner.b@example.in")

    headers_a = {"Authorization": f"Bearer {biz_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {biz_b['access_token']}"}

    # Business A creates a customer
    c_resp = client.post(
        "/api/customers",
        headers=headers_a,
        json={
            "full_name": "Rohan Verma",
            "phone": "9876543210",
            "consent_status": "opted_in",
            "city": "Bengaluru",
        },
    )
    assert c_resp.status_code == 201
    cust_a = c_resp.json()
    assert cust_a["phone_e164"] == "+919876543210"

    # Business B cannot see or edit Business A's customer
    list_b = client.get("/api/customers", headers=headers_b).json()
    assert list_b == []

    patch_b = client.patch(
        f"/api/customers/{cust_a['id']}",
        headers=headers_b,
        json={"full_name": "Tampered"},
    )
    assert patch_b.status_code == 404

    # Add a viewer user in Business A and confirm RBAC blocks writes
    viewer_resp = client.post(
        "/api/auth/team",
        headers=headers_a,
        json={
            "email": "viewer.a@example.in",
            "full_name": "Viewer User",
            "password": "Password@123",
            "role": "viewer",
        },
    )
    assert viewer_resp.status_code == 201

    login_viewer = client.post(
        "/api/auth/login",
        json={"email": "viewer.a@example.in", "password": "Password@123"},
    )
    assert login_viewer.status_code == 200
    viewer_headers = {"Authorization": f"Bearer {login_viewer.json()['access_token']}"}

    # Viewer can read, cannot create customers or update AI config
    assert client.get("/api/customers", headers=viewer_headers).status_code == 200
    assert (
        client.post(
            "/api/customers",
            headers=viewer_headers,
            json={"full_name": "Blocked", "phone": "9811112222"},
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/business/ai-config",
            headers=viewer_headers,
            json={"agent_name": "Hack"},
        ).status_code
        == 403
    )
