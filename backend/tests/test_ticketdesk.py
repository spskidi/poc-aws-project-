"""End-to-end API tests for TicketDesk running against MySQL 8.0."""

from __future__ import annotations

import os

from fastapi.testclient import TestClient


def login_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def create_requester(
    client: TestClient,
    username: str,
    email: str,
    full_name: str,
    password: str = "SafePass123!",
) -> tuple[dict, dict[str, str]]:
    admin_headers = login_headers(client, "admin", os.environ["ADMIN_PASSWORD"])
    resp = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "username": username,
            "email": email,
            "full_name": full_name,
            "role": "requester",
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json(), login_headers(client, username, password)


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_root_serves_html(client: TestClient) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
    assert "TicketDesk" in resp.text
    assert 'id="public-ticket-form"' in resp.text
    assert "Create Account" not in resp.text


def test_admin_login_page_is_separate_from_public_portal(client: TestClient) -> None:
    resp = client.get("/login", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/admin/login"

    admin_login = client.get("/admin/login")
    assert admin_login.status_code == 200
    assert 'id="login-form"' in admin_login.text
    assert "Create Account" not in admin_login.text


def test_admin_login_succeeds(client: TestClient, admin_password: str) -> None:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": admin_password})
    assert resp.status_code == 200
    body = resp.json()
    assert body["user"]["username"] == "admin"
    assert body["user"]["role"] == "admin"
    assert body["token"]
    assert "ticketdesk_session" in resp.cookies


def test_login_rejects_invalid_password(client: TestClient) -> None:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "definitely-wrong-password"})
    assert resp.status_code == 401


def test_requester_accounts_are_not_self_registered(client: TestClient, admin_password: str) -> None:
    user, _ = create_requester(client, "alice", "alice@example.com", "Alice Support")
    assert user["role"] == "requester"
    assert user["username"] == "alice"

    registration = client.post(
        "/api/auth/register",
        json={
            "username": "alice2",
            "email": "alice2@example.com",
            "full_name": "Alice Duplicate",
            "password": "AnotherPassword1!",
        },
    )
    assert registration.status_code == 404

    admin_headers = login_headers(client, "admin", admin_password)
    duplicate = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "username": "alice",
            "email": "alice2@example.com",
            "full_name": "Alice Duplicate",
            "role": "requester",
            "password": "AnotherPassword1!",
        },
    )
    assert duplicate.status_code == 409


def test_protected_routes_require_authentication(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/tickets").status_code == 401
    assert client.post("/api/tickets", json={"title": "No auth", "description": "Should fail"}).status_code == 401


def test_logout_clears_session_cookie(client: TestClient, admin_password: str) -> None:
    login_resp = client.post("/api/auth/login", json={"username": "admin", "password": admin_password})
    assert login_resp.status_code == 200

    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_create_ticket_assigns_key_and_default_status(client: TestClient) -> None:
    _, headers = create_requester(client, "bob", "bob@example.com", "Bob Jones")
    resp = client.post(
        "/api/tickets",
        headers=headers,
        json={
            "title": "Laptop Wi-Fi disconnects",
            "description": "Wi-Fi drops every 15 minutes on floor 3.",
            "priority": "high",
            "category": "network",
        },
    )
    assert resp.status_code == 201
    ticket = resp.json()
    assert ticket["ticket_key"].startswith("TD-")
    assert ticket["status"] == "open"
    assert ticket["priority"] == "high"
    assert ticket["category"] == "network"
    assert ticket["resolved_at"] is None


def test_create_ticket_validation_rejects_bad_input(client: TestClient) -> None:
    _, headers = create_requester(client, "carol", "carol@example.com", "Carol Lin")
    blank = client.post(
        "/api/tickets",
        headers=headers,
        json={"title": "   ", "description": "Valid enough description"},
    )
    assert blank.status_code == 422

    bad_priority = client.post(
        "/api/tickets",
        headers=headers,
        json={"title": "Monitor issue", "description": "Screen flickers randomly.", "priority": "urgent"},
    )
    assert bad_priority.status_code == 422


def test_public_ticket_can_be_tracked_and_updated_by_admin(
    client: TestClient,
    admin_password: str,
) -> None:
    created = client.post(
        "/api/public/tickets",
        json={
            "title": "Conference room display is blank",
            "description": "The display powers on but shows no input.",
            "category": "hardware",
            "priority": "medium",
        },
    )
    assert created.status_code == 201
    ticket = created.json()
    assert ticket["ticket_key"].startswith("TD-")
    assert len(ticket["tracking_code"]) >= 32
    assert ticket["status"] == "open"

    tracking_code = ticket["tracking_code"]
    public_status = client.get(f"/api/public/tickets/{tracking_code}")
    assert public_status.status_code == 200
    assert public_status.json()["status"] == "open"
    assert "description" not in public_status.json()

    queue = client.get("/api/public/tickets").json()
    assert queue["total"] == 1
    assert queue["items"][0]["ticket_key"] == ticket["ticket_key"]
    assert "description" not in queue["items"][0]
    stats = client.get("/api/public/tickets/stats").json()
    assert stats["total"] == 1
    assert stats["by_status"]["open"] == 1

    admin_headers = login_headers(client, "admin", admin_password)
    admin_queue = client.get("/api/tickets", headers=admin_headers).json()
    ticket_id = next(item["id"] for item in admin_queue["items"] if item["ticket_key"] == ticket["ticket_key"])
    admin_update = client.patch(
        f"/api/tickets/{ticket_id}",
        headers=admin_headers,
        json={"status": "in_progress"},
    )
    assert admin_update.status_code == 200
    assert client.get(f"/api/public/tickets/{tracking_code}").json()["status"] == "in_progress"
    assert client.get("/api/public/tickets").json()["items"][0]["status"] == "in_progress"

    missing = client.get(f"/api/public/tickets/{'x' * len(tracking_code)}")
    assert missing.status_code == 404


def test_requester_only_sees_own_tickets(client: TestClient) -> None:
    _, alice_headers = create_requester(client, "alice", "alice@example.com", "Alice")
    _, bob_headers = create_requester(client, "bob", "bob@example.com", "Bob")

    alice_ticket = client.post(
        "/api/tickets",
        headers=alice_headers,
        json={"title": "Alice VPN broken", "description": "Cannot connect to VPN gateway."},
    ).json()
    client.post(
        "/api/tickets",
        headers=bob_headers,
        json={"title": "Bob printer jam", "description": "Printer on floor 2 is jammed."},
    )

    alice_list = client.get("/api/tickets", headers=alice_headers).json()
    assert alice_list["total"] == 1
    assert alice_list["items"][0]["id"] == alice_ticket["id"]

    # Bob cannot fetch Alice's ticket directly
    assert client.get(f"/api/tickets/{alice_ticket['id']}", headers=bob_headers).status_code == 403


def test_staff_can_filter_and_search_tickets(client: TestClient, admin_password: str) -> None:
    _, user_headers = create_requester(client, "dave", "dave@example.com", "Dave")
    client.post(
        "/api/tickets",
        headers=user_headers,
        json={"title": "Outlook crashes", "description": "Crashes on startup", "priority": "high", "category": "software"},
    )
    client.post(
        "/api/tickets",
        headers=user_headers,
        json={"title": "Need mouse", "description": "Wireless mouse battery dead", "priority": "low", "category": "hardware"},
    )

    admin_headers = login_headers(client, "admin", admin_password)
    all_res = client.get("/api/tickets", headers=admin_headers).json()
    assert all_res["total"] == 2

    filtered = client.get("/api/tickets?priority=high&q=Outlook", headers=admin_headers).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["title"] == "Outlook crashes"


def test_status_resolved_sets_and_clears_resolved_at(client: TestClient, admin_password: str) -> None:
    admin_headers = login_headers(client, "admin", admin_password)
    created = client.post(
        "/api/tickets",
        headers=admin_headers,
        json={"title": "Reset MFA token", "description": "User got a new phone."},
    ).json()
    assert created["resolved_at"] is None

    resolved = client.patch(
        f"/api/tickets/{created['id']}",
        headers=admin_headers,
        json={"status": "resolved"},
    ).json()
    assert resolved["status"] == "resolved"
    assert resolved["resolved_at"] is not None

    reopened = client.patch(
        f"/api/tickets/{created['id']}",
        headers=admin_headers,
        json={"status": "open"},
    ).json()
    assert reopened["status"] == "open"
    assert reopened["resolved_at"] is None


def test_requester_cannot_change_workflow_fields(client: TestClient) -> None:
    _, headers = create_requester(client, "eve", "eve@example.com", "Eve")
    created = client.post(
        "/api/tickets",
        headers=headers,
        json={"title": "Password lock", "description": "Locked out of SSO."},
    ).json()

    resp = client.patch(f"/api/tickets/{created['id']}", headers=headers, json={"status": "resolved"})
    assert resp.status_code == 403


def test_delete_ticket_requires_admin(client: TestClient, admin_password: str) -> None:
    _, user_headers = create_requester(client, "frank", "frank@example.com", "Frank")
    created = client.post(
        "/api/tickets",
        headers=user_headers,
        json={"title": "Duplicate ticket", "description": "Created by accident."},
    ).json()

    assert client.delete(f"/api/tickets/{created['id']}", headers=user_headers).status_code == 403

    admin_headers = login_headers(client, "admin", admin_password)
    assert client.delete(f"/api/tickets/{created['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/tickets/{created['id']}", headers=admin_headers).status_code == 404


def test_comments_and_internal_note_visibility(client: TestClient, admin_password: str) -> None:
    _, user_headers = create_requester(client, "grace", "grace@example.com", "Grace")
    admin_headers = login_headers(client, "admin", admin_password)

    created = client.post(
        "/api/tickets",
        headers=user_headers,
        json={"title": "Cannot access repo", "description": "Need Git read access."},
    ).json()

    pub = client.post(
        f"/api/tickets/{created['id']}/comments",
        headers=admin_headers,
        json={"body": "Checking your group membership.", "is_internal": False},
    )
    assert pub.status_code == 201

    internal = client.post(
        f"/api/tickets/{created['id']}/comments",
        headers=admin_headers,
        json={"body": "Manager approval pending in HR tool.", "is_internal": True},
    )
    assert internal.status_code == 201

    admin_view = client.get(f"/api/tickets/{created['id']}", headers=admin_headers).json()
    assert len(admin_view["comments"]) == 2

    user_view = client.get(f"/api/tickets/{created['id']}", headers=user_headers).json()
    assert len(user_view["comments"]) == 1
    assert user_view["comments"][0]["is_internal"] is False


def test_requester_cannot_post_internal_note(client: TestClient) -> None:
    _, user_headers = create_requester(client, "heidi", "heidi@example.com", "Heidi")
    created = client.post(
        "/api/tickets",
        headers=user_headers,
        json={"title": "Slack notification bug", "description": "Not receiving mentions."},
    ).json()

    resp = client.post(
        f"/api/tickets/{created['id']}/comments",
        headers=user_headers,
        json={"body": "Trying internal note.", "is_internal": True},
    )
    assert resp.status_code == 403


def test_admin_can_create_and_list_users_requester_forbidden(client: TestClient, admin_password: str) -> None:
    _, req_headers = create_requester(client, "ivan", "ivan@example.com", "Ivan")
    assert client.get("/api/users", headers=req_headers).status_code == 403

    admin_headers = login_headers(client, "admin", admin_password)
    created = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "username": "agent1",
            "email": "agent1@example.com",
            "full_name": "Agent One",
            "role": "agent",
            "password": "AgentPassword1!",
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "agent"

    users = client.get("/api/users", headers=admin_headers).json()
    usernames = {u["username"] for u in users}
    assert {"admin", "ivan", "agent1"}.issubset(usernames)


def test_ticket_stats_counts(client: TestClient, admin_password: str) -> None:
    admin_headers = login_headers(client, "admin", admin_password)
    t1 = client.post(
        "/api/tickets",
        headers=admin_headers,
        json={"title": "Server alert", "description": "Disk usage at 90%.", "priority": "critical", "category": "other"},
    ).json()
    client.post(
        "/api/tickets",
        headers=admin_headers,
        json={"title": "Keyboard replacement", "description": "Spacebar sticks.", "priority": "low", "category": "hardware"},
    )
    client.patch(f"/api/tickets/{t1['id']}", headers=admin_headers, json={"status": "resolved"})

    stats = client.get("/api/tickets/stats", headers=admin_headers).json()
    assert stats["total"] == 2
    assert stats["open_count"] == 1
    assert stats["unassigned_open"] == 1
    assert stats["by_status"]["resolved"] == 1
    assert stats["by_status"]["open"] == 1
    assert stats["by_priority"]["critical"] == 1
    assert stats["by_priority"]["low"] == 1
