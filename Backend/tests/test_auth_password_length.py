"""Tests for password hashing behavior around bcrypt byte limits."""

from services import auth_service


def test_hash_password_long_utf8_password_uses_bcrypt_sha256_marker():
    long_password = "🔒" * 30 + "StrongPass123!"

    marker, hashed = auth_service.hash_password(long_password)

    assert marker == "bcrypt_sha256"
    assert hashed.startswith("$2")
    assert auth_service.verify_password(long_password, marker, hashed)


def test_hash_password_regular_length_uses_bcrypt_marker():
    password = "StrongPass123!"

    marker, hashed = auth_service.hash_password(password)

    assert marker == "bcrypt"
    assert hashed.startswith("$2")
    assert auth_service.verify_password(password, marker, hashed)
