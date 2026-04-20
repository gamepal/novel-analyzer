import pytest

from app.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_hash_and_verify_password():
    password = "supersecret123"
    hashed = hash_password(password)

    # Hash should not equal the raw password
    assert hashed != password

    # Correct password verifies
    assert verify_password(password, hashed) is True

    # Wrong password fails
    assert verify_password("wrongpassword", hashed) is False


def test_create_and_decode_access_token():
    subject = "00000000-0000-0000-0000-000000000001"
    role = "user"

    token = create_access_token(subject=subject, role=role, sid="test-sid")
    payload = decode_token(token)

    assert payload is not None
    assert payload["sub"] == subject
    assert payload["role"] == role
    assert payload["type"] == "access"
    assert payload["sid"] == "test-sid"


def test_create_and_decode_refresh_token():
    subject = "00000000-0000-0000-0000-000000000002"

    token = create_refresh_token(subject=subject, sid="test-sid")
    payload = decode_token(token)

    assert payload is not None
    assert payload["sub"] == subject
    assert payload["type"] == "refresh"
    assert payload["sid"] == "test-sid"


def test_decode_invalid_token():
    result = decode_token("this.is.not.a.valid.token")
    assert result is None


def test_decode_tampered_token():
    token = create_access_token(subject="some-id", role="user", sid="test-sid")
    tampered = token + "tampered"
    assert decode_token(tampered) is None


def test_access_token_includes_sid():
    token = create_access_token(subject="u1", role="user", sid="abc123")
    payload = decode_token(token)
    assert payload["sid"] == "abc123"


def test_refresh_token_includes_sid():
    token = create_refresh_token(subject="u1", sid="abc123")
    payload = decode_token(token)
    assert payload["sid"] == "abc123"
