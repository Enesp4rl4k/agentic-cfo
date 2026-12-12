"""JWT handling after the python-jose -> PyJWT swap: tokens issued by the old library keep validating, and
the decoder only accepts what the app issues (HS256, unexpired, with `exp` and `sub`)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import timedelta

import jwt
import pytest

from app.services import auth
from app.services.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    token_is_current,
)

_FAR_FUTURE = 4102444800  # 2100-01-01, so no test reads the clock
_LONG_AGO = 946684800  # 2000-01-01
_PAST_ISH = 1700000000


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _jose_style_token(claims: dict, secret: str, alg: str = "HS256") -> str:
    """Byte-for-byte what python-jose 3.5 produced: compact JSON, header {"alg","typ"}, HMAC-SHA256."""
    header = _b64(json.dumps({"alg": alg, "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), f"{header}.{body}".encode(), hashlib.sha256).digest()
    return f"{header}.{body}.{_b64(sig)}"


@pytest.fixture
def secret(monkeypatch: pytest.MonkeyPatch) -> str:
    value = "test-secret-for-jwt-compat-0123456789abcdef"
    monkeypatch.setattr(auth, "_secret", lambda: value)
    return value


def _claims(**over: object) -> dict:
    now = _PAST_ISH
    base = {"sub": "user-1", "email": "a@b.co", "role": "analyst", "type": "access", "tv": 2,
            "exp": _FAR_FUTURE, "iat": now, "jti": "j-1"}
    base.update(over)
    return base


def test_token_in_the_old_library_format_still_decodes(secret: str) -> None:
    payload = decode_token(_jose_style_token(_claims(), secret))
    assert payload["sub"] == "user-1" and payload["type"] == "access" and token_is_current(payload, 2)


def test_hard_coded_old_token_decodes() -> None:
    # python-jose wire format (hand-rolled above), fixed secret, exp in 2100: not tied to the clock or the app secret.
    secret = "compat-secret-compat-secret-compat-00"
    token = _jose_style_token({"sub": "u", "type": "refresh", "tv": 0, "exp": 4102444800, "iat": 1700000000, "jti": "x"}, secret)
    assert token.startswith("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.")
    from unittest.mock import patch

    with patch.object(auth, "_secret", lambda: secret):
        assert decode_token(token)["type"] == "refresh"


def test_new_tokens_round_trip_and_keep_their_claims(secret: str) -> None:
    access = decode_token(create_access_token("u1", "e@x.co", "owner", token_version=3))
    refresh = decode_token(create_refresh_token("u1", token_version=3))
    assert (access["sub"], access["email"], access["role"], access["type"], access["tv"]) == ("u1", "e@x.co", "owner", "access", 3)
    assert refresh["type"] == "refresh" and {"exp", "iat", "jti"} <= set(access) and isinstance(access["exp"], int)
    assert jwt.get_unverified_header(create_access_token("u1", "e@x.co", "owner"))["alg"] == "HS256"


def test_token_without_a_type_or_iat_claim_still_decodes(secret: str) -> None:
    claims = _claims()
    del claims["iat"], claims["jti"], claims["tv"]
    payload = decode_token(_jose_style_token(claims, secret))
    assert token_is_current(payload, 0)


def test_future_iat_is_tolerated_like_the_old_library(secret: str) -> None:
    assert decode_token(_jose_style_token(_claims(iat=_FAR_FUTURE - 1), secret))["sub"] == "user-1"


def test_expired_token_is_rejected(secret: str) -> None:
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(_jose_style_token(_claims(exp=_LONG_AGO), secret))
    assert issubclass(jwt.ExpiredSignatureError, jwt.InvalidTokenError)
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(create_access_token("u", "e", "r", expires_delta=timedelta(seconds=-30)))


@pytest.mark.parametrize("missing", ["exp", "sub"])
def test_required_claims_are_mandatory(secret: str, missing: str) -> None:
    claims = _claims()
    del claims[missing]
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(_jose_style_token(claims, secret))


def test_alg_none_is_rejected(secret: str) -> None:
    header = _b64(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    token = f"{header}.{_b64(json.dumps(_claims()).encode())}."
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(token)


@pytest.mark.parametrize("alg", ["HS384", "HS512"])
def test_other_hmac_algorithms_are_rejected(secret: str, alg: str) -> None:
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(jwt.encode(_claims(), secret, algorithm=alg))


def test_asymmetric_token_is_rejected(secret: str) -> None:
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(jwt.encode(_claims(), key, algorithm="RS256"))


def test_wrong_secret_and_garbage_are_invalid_token_errors(secret: str) -> None:
    for bad in (_jose_style_token(_claims(), "another-secret-another-secret-0123456"), "not-a-jwt", "", "a.b.c"):
        with pytest.raises(jwt.InvalidTokenError):
            decode_token(bad)
