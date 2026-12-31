"""Phase 2 authentication tests (run on both SQLite and PostgreSQL)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.core.security import create_access_token, decode_access_token, verify_password
from app.models import User, UserRole


def test_register_hashes_password_and_forces_farmer_role(client, db_session):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "  Asha Farmer  ",
            "email": "Asha@Example.COM",
            "password": "StrongPassword123!",
            "role": "admin",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Asha Farmer"
    assert data["email"] == "asha@example.com"
    assert data["role"] == UserRole.FARMER.value
    assert "password" not in data
    assert "password_hash" not in data

    saved = db_session.scalar(select(User).where(User.email == "asha@example.com"))
    assert saved is not None
    assert saved.role == UserRole.FARMER.value
    assert saved.password_hash != "StrongPassword123!"
    assert verify_password("StrongPassword123!", saved.password_hash) is True


def test_register_rejects_duplicate_email_case_insensitively(client):
    first = client.post(
        "/api/auth/register",
        json={
            "name": "First User",
            "email": "Farmer.One@Example.com",
            "password": "ValidPassword1!",
        },
    )
    assert first.status_code == 201

    second = client.post(
        "/api/auth/register",
        json={
            "name": "Duplicate User",
            "email": "farmer.one@example.com",
            "password": "ValidPassword2!",
        },
    )
    assert second.status_code == 409
    assert "already exists" in second.json()["detail"].lower()


def test_register_rejects_short_password_and_blank_name(client):
    short_pw = client.post(
        "/api/auth/register",
        json={
            "name": "Short Pass",
            "email": "short@example.com",
            "password": "1234567",
        },
    )
    assert short_pw.status_code == 422

    blank_name = client.post(
        "/api/auth/register",
        json={
            "name": "   ",
            "email": "blank@example.com",
            "password": "ValidPassword1!",
        },
    )
    assert blank_name.status_code == 422


def test_login_issues_expiring_jwt_and_me_returns_profile(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Meera Nair",
            "email": "Meera@Example.com",
            "password": "ValidPassword123!",
        },
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/auth/login",
        json={
            "email": "meera@example.com",
            "password": "ValidPassword123!",
        },
    )
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["user"]["email"] == "meera@example.com"
    assert body["user"]["role"] == "farmer"

    payload = decode_access_token(body["access_token"])
    assert payload["sub"] == str(reg.json()["id"])
    assert payload["exp"] > payload["iat"]
    assert payload["role"] == "farmer"

    me = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "meera@example.com"
    assert me.json()["name"] == "Meera Nair"


def test_login_rejects_wrong_password_or_unknown_email(client):
    client.post(
        "/api/auth/register",
        json={
            "name": "Ravi",
            "email": "ravi@example.com",
            "password": "CorrectPassword1!",
        },
    )

    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "ravi@example.com", "password": "WrongPassword1!"},
    )
    assert wrong_pw.status_code == 401

    unknown = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "CorrectPassword1!"},
    )
    assert unknown.status_code == 401


def test_me_rejects_missing_invalid_and_expired_tokens(client):
    assert client.get("/api/auth/me").status_code == 401

    invalid = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer not-a-real-jwt"},
    )
    assert invalid.status_code == 401

    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Expired User",
            "email": "expired@example.com",
            "password": "ValidPassword123!",
        },
    )
    user_id = str(reg.json()["id"])
    expired_token, _ = create_access_token(
        subject=user_id,
        expires_delta=timedelta(seconds=-10),
    )
    expired = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired.status_code == 401
    assert "expired" in expired.json()["detail"].lower()


def test_me_rejects_deleted_user_token(client, db_session):
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Ghost User",
            "email": "ghost@example.com",
            "password": "ValidPassword123!",
        },
    )
    user_id = reg.json()["id"]
    token, _ = create_access_token(subject=str(user_id))

    user = db_session.scalar(select(User).where(User.id == user_id))
    db_session.delete(user)
    db_session.commit()

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
