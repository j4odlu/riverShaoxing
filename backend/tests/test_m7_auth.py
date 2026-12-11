import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlmodel import select

from app.core.config import settings
from app.main import create_app
from app.models import AuthThrottle, User
from app.utils import generate_password_reset_token, render_email_template

API = "/api/v1"


def login(client, email, password):
    return client.post(
        API + "/login/access-token", data={"username": email, "password": password}
    )


def test_shared_auth_throttle_concurrent_failures_expiry_and_recovery(
    client, db, monkeypatch
):
    monkeypatch.setattr(settings, "LOGIN_ACCOUNT_IP_LIMIT", 2)
    email = "m7-missing-" + uuid.uuid4().hex + "@demo.example.com"
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(
            pool.map(
                lambda _: login(client, email, "invalid-password").status_code, range(6)
            )
        )
    assert sorted(codes) == [400, 400, 429, 429, 429, 429]
    denied = login(client, email, "invalid-password")
    assert denied.status_code == 429 and int(denied.headers["Retry-After"]) > 0
    rows = db.exec(select(AuthThrottle)).all()
    assert rows and all(len(r.key) == 64 and "@" not in r.key for r in rows)
    for row in rows:
        row.expires_at = db.scalar(select(func.clock_timestamp())) - timedelta(
            seconds=1
        )
        db.add(row)
    db.commit()
    assert login(client, email, "invalid-password").status_code == 400
    # No SMTP call or fake-mail mock: unknown address gets the same generic result.
    monkeypatch.setattr(settings, "PUBLIC_ACCOUNT_IP_LIMIT", 2)
    assert client.post(API + "/password-recovery/" + email).status_code == 200
    assert client.post(API + "/password-recovery/" + email).status_code == 200
    assert client.post(API + "/password-recovery/" + email).status_code == 429


def test_password_change_and_reset_revoke_existing_credentials_and_reset_replay(
    client, db
):
    email = "m7-token-" + uuid.uuid4().hex + "@demo.example.com"
    password = uuid.uuid4().hex
    assert (
        client.post(
            API + "/users/signup", json={"email": email, "password": password}
        ).status_code
        == 200
    )
    response = login(client, email, password)
    assert response.status_code == 200, response.text
    old = {"Authorization": "Bearer " + response.json()["access_token"]}
    old_reset = generate_password_reset_token(email)
    newpass = uuid.uuid4().hex
    response = client.patch(
        API + "/users/me/password",
        headers=old,
        json={"current_password": password, "new_password": newpass},
    )
    assert response.status_code == 200, response.text
    assert client.get(API + "/users/me", headers=old).status_code == 403
    assert (
        client.post(
            API + "/reset-password/",
            json={"token": old_reset, "new_password": password},
        ).status_code
        == 400
    )
    response = login(client, email, newpass)
    assert response.status_code == 200
    second = {"Authorization": "Bearer " + response.json()["access_token"]}
    db.expire_all()
    user = db.exec(select(User).where(User.email == email)).one()
    reset = generate_password_reset_token(email, auth_version=user.auth_version)
    # A reset JWT is not an access JWT; it must be rejected before any UUID query.
    assert (
        client.get(
            API + "/users/me", headers={"Authorization": "Bearer " + reset}
        ).status_code
        == 403
    )
    reset_body = {"token": reset, "new_password": password}
    assert client.post(API + "/reset-password/", json=reset_body).status_code == 200
    assert client.post(API + "/reset-password/", json=reset_body).status_code == 400
    assert client.get(API + "/users/me", headers=second).status_code == 403
    assert login(client, email, password).status_code == 200


def test_production_docs_and_signup_are_closed_and_cors_is_exact(monkeypatch):
    monkeypatch.setattr(settings, "FASTAPI_ENV", None)
    monkeypatch.setattr(settings, "ENABLE_API_DOCS", False)
    monkeypatch.setattr(settings, "ENABLE_PUBLIC_SIGNUP", False)
    monkeypatch.setattr(settings, "BUSINESS_WORKER_ENABLED", False)
    app = create_app()
    assert app.openapi_url is None
    assert not any(
        getattr(r, "path", "").startswith(API + "/private") for r in app.routes
    )
    assert not any(
        getattr(r, "path", None) in ("/docs", "/redoc", API + "/openapi.json")
        for r in app.routes
    )
    with TestClient(app) as c:
        assert (
            c.post(
                API + "/private/users/",
                json={
                    "email": "m7-disabled@example.com",
                    "password": uuid.uuid4().hex,
                    "full_name": "M7禁生产测试入口",
                },
            ).status_code
            == 404
        )
        assert (
            c.get(
                API + "/openapi.json", headers={"Accept": "application/json"}
            ).status_code
            == 404
        )
        assert (
            c.post(
                API + "/users/signup",
                json={"email": "m7-public@example.com", "password": uuid.uuid4().hex},
            ).status_code
            == 403
        )
        blocked = c.options(
            API + "/users/me",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert (
            blocked.status_code == 400
            and "access-control-allow-origin" not in blocked.headers
        )
        accepted = c.options(
            API + "/users/me",
            headers={
                "Origin": settings.FRONTEND_HOST,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert (
            accepted.status_code == 200
            and accepted.headers["access-control-allow-origin"]
            == settings.FRONTEND_HOST
        )
        c.cookies.set("access_token", "not-a-bearer-header")
        assert c.get(API + "/users/me").status_code in (401, 403)


def test_email_html_escapes_untrusted_template_values():
    rendered = render_email_template(
        template_name="test_email.html",
        context={
            "project_name": "<script>bad()</script>",
            "email": "<img src=x onerror=bad()>",
        },
    )
    assert (
        "<script>bad()" not in rendered and "<img src=x onerror=bad()>" not in rendered
    )
    assert "&lt;script&gt;" in rendered and "&lt;img" in rendered


def test_ip_throttle_does_not_grow_account_rows_after_limit(client, db, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_IP_LIMIT", 2)
    for n in range(2):
        assert (
            login(
                client,
                f"m7-missing-{uuid.uuid4().hex}-{n}@demo.example.com",
                "invalid-password",
            ).status_code
            == 400
        )
    for n in range(3):
        assert (
            login(
                client,
                f"m7-blocked-{uuid.uuid4().hex}-{n}@demo.example.com",
                "invalid-password",
            ).status_code
            == 429
        )
    assert len(db.exec(select(AuthThrottle)).all()) == 3
