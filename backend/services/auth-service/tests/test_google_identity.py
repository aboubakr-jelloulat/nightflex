import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth.exceptions import GoogleAuthError

from src.app import google_auth as google
from src.core.config import settings
from src.core.security import hash_token


@pytest.fixture
def config(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "private-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "https://nightflex.test/api/v1/auth/google/callback")


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.mark.parametrize("invalid", [None, "audience", "issuer", "expiry", "signature"])
def test_google_library_verifies_real_signed_tokens(config, monkeypatch, signing_key, invalid):
    claims = {"sub": "google-id", "aud": "test-client", "iss": "https://accounts.google.com",
              "iat": int(time.time())-30, "exp": int(time.time())+300}
    if invalid == "audience": claims["aud"] = "someone-elses-client"
    if invalid == "issuer": claims["iss"] = "https://attacker.test"
    if invalid == "expiry": claims["exp"] = int(time.time())-10
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048) if invalid == "signature" else signing_key
    token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key"})
    public = signing_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    def certificate_request(**kwargs):
        assert kwargs["url"].startswith("https://www.googleapis.com/")
        assert kwargs["timeout"] == 10
        return type("CertificateResponse", (), {"status": 200, "data": json.dumps({"test-key": public}).encode()})()

    monkeypatch.setattr(google, "GoogleRequest", lambda: certificate_request)
    if invalid:
        with pytest.raises((ValueError, GoogleAuthError)):
            google._verify_id_token(token)
    else:
        assert google._verify_id_token(token)["sub"] == "google-id"


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [None, "nonce", "email", "email_verified", "sub", "azp", "missing_token"])
async def test_exchange_checks_identity_and_keeps_secrets_in_post_body(config, monkeypatch, invalid):
    claims = {"sub": "google-id", "nonce": "expected-nonce", "email": "user@example.com", "email_verified": True,
              "given_name": "First", "family_name": "Last", "azp": "test-client"}
    if invalid in claims:
        claims[invalid] = {"nonce":"other-nonce", "email":"not-an-email", "email_verified":False, "sub":"", "azp":"wrong-client"}[invalid]
    monkeypatch.setattr(google, "_verify_id_token", lambda token: claims)
    original_client = httpx.AsyncClient

    def token_endpoint(request):
        assert request.method == "POST"
        assert str(request.url) == google.TOKEN_URL
        body = request.content.decode()
        assert "client_secret=private-secret" in body
        assert "code_verifier=private-verifier" in body
        assert "grant_type=authorization_code" in body
        return httpx.Response(200, json={} if invalid == "missing_token" else {"id_token": "signed-token"})

    monkeypatch.setattr(google.httpx, "AsyncClient", lambda **kwargs: original_client(transport=httpx.MockTransport(token_endpoint), **kwargs))
    if invalid:
        with pytest.raises(ValueError):
            await google.exchange_identity("authorization-code", "private-verifier", hash_token("expected-nonce"))
    else:
        identity = await google.exchange_identity("authorization-code", "private-verifier", hash_token("expected-nonce"))
        assert identity == {"google_sub":"google-id", "email":"user@example.com", "first_name":"First", "last_name":"Last"}
