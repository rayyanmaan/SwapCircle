"""Comprehensive unit tests for authentication service functions."""

import pytest
from services import auth_service


class TestHashPassword:
    """Tests for hash_password function."""

    def test_hash_password_regular_returns_bcrypt_marker(self):
        """Regular length passwords should use bcrypt."""
        password = "StrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert marker == "bcrypt"
        assert hashed.startswith("$2")

    def test_hash_password_long_utf8_returns_bcrypt_sha256_marker(self):
        """Long UTF-8 passwords should use bcrypt_sha256."""
        long_password = "🔒" * 30 + "StrongPass123!"
        marker, hashed = auth_service.hash_password(long_password)
        assert marker == "bcrypt_sha256"
        assert hashed.startswith("$2")

    def test_hash_password_exactly_72_bytes_uses_bcrypt(self):
        """Password of exactly 72 bytes should use bcrypt."""
        password = "a" * 72
        marker, hashed = auth_service.hash_password(password)
        assert marker == "bcrypt"
        assert hashed.startswith("$2")

    def test_hash_password_73_bytes_uses_bcrypt_sha256(self):
        """Password of 73 bytes should use bcrypt_sha256."""
        password = "a" * 73
        marker, hashed = auth_service.hash_password(password)
        assert marker == "bcrypt_sha256"
        assert hashed.startswith("$2")

    def test_hash_password_special_characters(self):
        """Password with special characters should hash correctly."""
        password = "Pass!@#$%^&*()_+-=[]{}|;:,.<>?/`~123"
        marker, hashed = auth_service.hash_password(password)
        assert marker == "bcrypt"
        assert hashed.startswith("$2")

    def test_hash_password_unicode_mixed_short(self):
        """Unicode mixed with ASCII in short password."""
        password = "Test123!🔐"
        marker, hashed = auth_service.hash_password(password)
        assert marker == "bcrypt"
        assert hashed.startswith("$2")

    def test_hash_password_multiple_calls_produce_different_hashes(self):
        """Same password hashed twice should produce different hashes (different salt)."""
        password = "StrongPass123!"
        _, hash1 = auth_service.hash_password(password)
        _, hash2 = auth_service.hash_password(password)
        assert hash1 != hash2


class TestVerifyPassword:
    """Tests for verify_password function."""

    def test_verify_password_bcrypt_correct_password(self):
        """Should verify correct password with bcrypt hash."""
        password = "StrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert auth_service.verify_password(password, marker, hashed)

    def test_verify_password_bcrypt_incorrect_password(self):
        """Should reject incorrect password with bcrypt hash."""
        password = "StrongPass123!"
        wrong_password = "WrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert not auth_service.verify_password(wrong_password, marker, hashed)

    def test_verify_password_bcrypt_sha256_correct_password(self):
        """Should verify correct password with bcrypt_sha256 hash."""
        password = "🔒" * 30 + "StrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert auth_service.verify_password(password, marker, hashed)

    def test_verify_password_bcrypt_sha256_incorrect_password(self):
        """Should reject incorrect password with bcrypt_sha256 hash."""
        password = "🔒" * 30 + "StrongPass123!"
        wrong_password = "🔒" * 30 + "WrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert not auth_service.verify_password(wrong_password, marker, hashed)

    def test_verify_password_empty_hash(self):
        """Should return False for empty hash."""
        assert not auth_service.verify_password("password", "bcrypt", "")

    def test_verify_password_none_hash(self):
        """Should return False for None hash."""
        assert not auth_service.verify_password("password", "bcrypt", None)

    def test_verify_password_wrong_marker_bcrypt(self):
        """Should handle wrong marker gracefully."""
        password = "StrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert not auth_service.verify_password(password, "wrong_marker", hashed)

    def test_verify_password_case_sensitive(self):
        """Password verification should be case-sensitive."""
        password = "StrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert not auth_service.verify_password("strongpass123!", marker, hashed)

    def test_verify_password_with_spaces(self):
        """Password with leading/trailing spaces should not match."""
        password = "StrongPass123!"
        marker, hashed = auth_service.hash_password(password)
        assert not auth_service.verify_password(" StrongPass123!", marker, hashed)
        assert not auth_service.verify_password("StrongPass123! ", marker, hashed)


class TestCreateAccessToken:
    """Tests for create_access_token function."""

    def test_create_access_token_returns_string(self):
        """Should return a JWT token string."""
        token = auth_service.create_access_token("user123")
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_access_token_different_for_different_users(self):
        """Should create different tokens for different user IDs."""
        token1 = auth_service.create_access_token("user1")
        token2 = auth_service.create_access_token("user2")
        assert token1 != token2

    def test_create_access_token_same_user_different_tokens(self):
        """Should create different tokens even for same user (different iat)."""
        token1 = auth_service.create_access_token("user1")
        token2 = auth_service.create_access_token("user1")
        assert token1 != token2


class TestCreateRefreshToken:
    """Tests for create_refresh_token function."""

    def test_create_refresh_token_returns_string(self):
        """Should return a JWT token string."""
        token = auth_service.create_refresh_token("user123")
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_refresh_token_different_from_access_token(self):
        """Refresh token should be different from access token for same user."""
        access = auth_service.create_access_token("user1")
        refresh = auth_service.create_refresh_token("user1")
        assert access != refresh


class TestGetUserIdFromToken:
    """Tests for get_user_id_from_token function."""

    def test_get_user_id_from_valid_access_token(self):
        """Should extract user ID from valid access token."""
        user_id = "user123"
        token = auth_service.create_access_token(user_id)
        extracted_id = auth_service.get_user_id_from_token(token, "access")
        assert extracted_id == user_id

    def test_get_user_id_from_valid_refresh_token(self):
        """Should extract user ID from valid refresh token."""
        user_id = "user456"
        token = auth_service.create_refresh_token(user_id)
        extracted_id = auth_service.get_user_id_from_token(token, "refresh")
        assert extracted_id == user_id

    def test_get_user_id_from_token_wrong_type(self):
        """Should return None when token type doesn't match expected."""
        access_token = auth_service.create_access_token("user1")
        extracted = auth_service.get_user_id_from_token(access_token, "refresh")
        assert extracted is None

    def test_get_user_id_from_invalid_token(self):
        """Should return None for invalid token."""
        extracted = auth_service.get_user_id_from_token("invalid.token.here")
        assert extracted is None

    def test_get_user_id_from_empty_token(self):
        """Should return None for empty token."""
        extracted = auth_service.get_user_id_from_token("")
        assert extracted is None


class TestVerifyAccessToken:
    """Tests for verify_access_token function."""

    def test_verify_valid_access_token(self):
        """Should verify valid access token."""
        token = auth_service.create_access_token("user1")
        assert auth_service.verify_access_token(token)

    def test_verify_invalid_access_token(self):
        """Should reject invalid access token."""
        assert not auth_service.verify_access_token("invalid.token.here")

    def test_verify_refresh_token_as_access_fails(self):
        """Should reject refresh token when checking for access token."""
        refresh_token = auth_service.create_refresh_token("user1")
        assert not auth_service.verify_access_token(refresh_token)


class TestValidatePasswordStrength:
    """Tests for validate_password_strength function."""

    def test_validate_strong_password(self):
        """Strong password should pass validation."""
        result = auth_service.validate_password_strength("StrongPass123!")
        assert result is None

    def test_validate_too_short_password(self):
        """Password shorter than 12 chars should fail."""
        result = auth_service.validate_password_strength("Short1!")
        assert result is not None
        assert "12 characters" in result

    def test_validate_no_uppercase(self):
        """Password without uppercase should fail."""
        result = auth_service.validate_password_strength("strongpass123!")
        assert result is not None
        assert "uppercase" in result

    def test_validate_no_lowercase(self):
        """Password without lowercase should fail."""
        result = auth_service.validate_password_strength("STRONGPASS123!")
        assert result is not None
        assert "lowercase" in result

    def test_validate_no_digit(self):
        """Password without digit should fail."""
        result = auth_service.validate_password_strength("StrongPassXyz!")
        assert result is not None
        assert "number" in result

    def test_validate_no_special_char(self):
        """Password without special character should fail."""
        result = auth_service.validate_password_strength("StrongPass123ABC")
        assert result is not None
        assert "special character" in result

    def test_validate_minimal_strong_password(self):
        """Minimal 12-char password with all requirements should pass."""
        result = auth_service.validate_password_strength("StrongPass1!")
        assert result is None


class TestCheckRateLimit:
    """Tests for check_rate_limit function."""

    def test_rate_limit_allows_under_threshold(self):
        """Should allow requests under the threshold."""
        key = "test_key_1"
        for _ in range(5):
            assert auth_service.check_rate_limit(key, max_requests=10, window_seconds=60)

    def test_rate_limit_blocks_over_threshold(self):
        """Should block requests over the threshold."""
        key = "test_key_2"
        for _ in range(10):
            auth_service.check_rate_limit(key, max_requests=10, window_seconds=60)
        assert not auth_service.check_rate_limit(key, max_requests=10, window_seconds=60)

    def test_rate_limit_different_keys_independent(self):
        """Rate limits for different keys should be independent."""
        key1 = "test_key_3"
        key2 = "test_key_4"
        for _ in range(10):
            auth_service.check_rate_limit(key1, max_requests=10, window_seconds=60)
        assert auth_service.check_rate_limit(key2, max_requests=10, window_seconds=60)


class TestLoginAttemptLocking:
    """Tests for login attempt locking functions."""

    def test_record_and_check_failed_logins(self):
        """Should record failed logins and trigger lockout."""
        identifier = "test_user_1"
        for _ in range(5):
            auth_service.record_failed_login(identifier)
        assert auth_service.is_login_locked(identifier, max_attempts=5, window_seconds=900)

    def test_clear_failed_logins(self):
        """Should clear failed login attempts."""
        identifier = "test_user_2"
        for _ in range(5):
            auth_service.record_failed_login(identifier)
        auth_service.clear_failed_logins(identifier)
        assert not auth_service.is_login_locked(identifier, max_attempts=5, window_seconds=900)

    def test_different_identifiers_independent(self):
        """Failed logins for different identifiers should be independent."""
        id1 = "user_1"
        id2 = "user_2"
        for _ in range(5):
            auth_service.record_failed_login(id1)
        assert not auth_service.is_login_locked(id2, max_attempts=5, window_seconds=900)


class TestGenerateToken:
    """Tests for generate_token function."""

    def test_generate_token_returns_tuple(self):
        """Should return a tuple of (raw_token, token_hash)."""
        result = auth_service.generate_token()
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_generate_token_raw_and_hash_different(self):
        """Raw token and hash should be different."""
        raw, hashed = auth_service.generate_token()
        assert raw != hashed

    def test_generate_token_unique_tokens(self):
        """Each generated token should be unique."""
        raw1, _ = auth_service.generate_token()
        raw2, _ = auth_service.generate_token()
        assert raw1 != raw2

    def test_generate_token_hash_is_valid_sha256(self):
        """Hash should be a valid SHA-256 hex string."""
        _, hashed = auth_service.generate_token()
        assert len(hashed) == 64  # SHA-256 hex is 64 characters
        assert all(c in "0123456789abcdef" for c in hashed)
