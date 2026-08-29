from datetime import datetime, timedelta, timezone
from hashlib import sha256

import jwt
import pytest

from src.core.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from src.core.config import settings


class TestPasswordHashing:
    def test_hash_password_returns_argon2_hash(self):
        result = hash_password("testpassword123")
        assert result.startswith("$argon2")

    def test_verify_password_correct(self):
        password = "mypassword"
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True

    def test_verify_password_incorrect(self):
        hashed = hash_password("correctpassword")
        assert verify_password("wrongpassword", hashed) is False

    def test_verify_password_empty_string(self):
        hashed = hash_password("password")
        assert verify_password("", hashed) is False

    def test_verify_password_invalid_hash(self):
        assert verify_password("password", "not-a-hash") is False

    def test_same_password_different_hashes(self):
        h1 = hash_password("samepassword")
        h2 = hash_password("samepassword")
        assert h1 != h2

    def test_hash_password_empty_string(self):
        result = hash_password("")
        assert result.startswith("$argon2")
        assert verify_password("", result) is True


class TestJWT:
    def test_create_access_token_returns_string(self):
        token = create_access_token(subject="user-123")
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_and_decode_token(self):
        subject = "user-456"
        token = create_access_token(subject=subject)
        payload = decode_access_token(token)
        assert payload["sub"] == subject
        assert payload["iss"] == settings.JWT_ISSUER
        assert payload["aud"] == settings.JWT_AUDIENCE

    def test_decode_token_with_wrong_secret(self):
        token = jwt.encode(
            {"sub": "user", "exp": datetime.now(timezone.utc) + timedelta(minutes=15)},
            "wrong-secret",
            algorithm="HS256",
        )
        with pytest.raises(jwt.InvalidSignatureError):
            decode_access_token(token)

    def test_decode_expired_token(self):
        payload = {
            "sub": "user-789",
            "jti": "test-jti",
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": datetime.now(timezone.utc) - timedelta(minutes=30),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=15),
        }
        token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_access_token(token)

    def test_decode_token_wrong_issuer(self):
        payload = {
            "sub": "user",
            "jti": "test-jti",
            "iss": "wrong-issuer",
            "aud": settings.JWT_AUDIENCE,
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
        }
        token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")
        with pytest.raises(jwt.InvalidIssuerError):
            decode_access_token(token)

    def test_decode_token_wrong_audience(self):
        payload = {
            "sub": "user",
            "jti": "test-jti",
            "iss": settings.JWT_ISSUER,
            "aud": "wrong-audience",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
        }
        token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")
        with pytest.raises(jwt.InvalidAudienceError):
            decode_access_token(token)

    def test_decode_token_tampered_payload(self):
        token = create_access_token(subject="user")
        parts = token.split(".")
        tampered = parts[0] + "." + parts[1][:-1] + ("A" if parts[1][-1] != "A" else "B") + "." + parts[2]
        with pytest.raises(jwt.DecodeError):
            decode_access_token(tampered)

    def test_decode_malformed_token(self):
        with pytest.raises(jwt.DecodeError):
            decode_access_token("not.a.valid.token")


class TestOpaqueToken:
    def test_generate_opaque_token_returns_string(self):
        token = generate_opaque_token()
        assert isinstance(token, str)
        assert len(token) > 0

    def test_generate_unique_tokens(self):
        tokens = {generate_opaque_token() for _ in range(100)}
        assert len(tokens) == 100


class TestHashToken:
    def test_hash_token_returns_sha256(self):
        token = "test-token"
        result = hash_token(token)
        expected = sha256(token.encode("utf-8")).hexdigest()
        assert result == expected

    def test_hash_token_deterministic(self):
        token = "same-token"
        assert hash_token(token) == hash_token(token)

    def test_hash_token_different_inputs(self):
        assert hash_token("token1") != hash_token("token2")
