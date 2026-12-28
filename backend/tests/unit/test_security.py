"""
Unit tests for security.py — password hashing and JWT encode/decode.
All tests are pure with no DB or HTTP calls.
"""
import time
from datetime import timedelta

import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


# ============================================================
# Password hashing
# ============================================================

class TestPasswordHashing:
    def test_hash_is_not_plaintext(self):
        hashed = hash_password("mysecret")
        assert hashed != "mysecret"

    def test_correct_password_verifies(self):
        hashed = hash_password("correct-password")
        assert verify_password("correct-password", hashed) is True

    def test_wrong_password_fails(self):
        hashed = hash_password("correct-password")
        assert verify_password("wrong-password", hashed) is False

    def test_empty_password_hashes_and_verifies(self):
        hashed = hash_password("")
        assert verify_password("", hashed) is True
        assert verify_password("notempty", hashed) is False

    def test_same_password_produces_different_hashes(self):
        # bcrypt uses a random salt each time
        h1 = hash_password("password")
        h2 = hash_password("password")
        assert h1 != h2

    def test_both_hashes_still_verify(self):
        h1 = hash_password("password")
        h2 = hash_password("password")
        assert verify_password("password", h1) is True
        assert verify_password("password", h2) is True


# ============================================================
# JWT creation and decoding
# ============================================================

class TestJWT:
    def test_decoded_subject_matches_encoded(self):
        subject = "550e8400-e29b-41d4-a716-446655440000"
        token = create_access_token(subject)
        assert decode_access_token(token) == subject

    def test_expired_token_returns_none(self):
        token = create_access_token("some-user-id", expires_delta=timedelta(seconds=-1))
        assert decode_access_token(token) is None

    def test_invalid_token_returns_none(self):
        assert decode_access_token("not.a.valid.token") is None

    def test_empty_string_returns_none(self):
        assert decode_access_token("") is None

    def test_tampered_token_returns_none(self):
        token = create_access_token("user-id")
        tampered = token[:-4] + "XXXX"
        assert decode_access_token(tampered) is None

    def test_token_with_custom_expiry_is_valid(self):
        token = create_access_token("user-id", expires_delta=timedelta(hours=1))
        assert decode_access_token(token) == "user-id"

    def test_different_subjects_produce_different_tokens(self):
        t1 = create_access_token("user-a")
        t2 = create_access_token("user-b")
        assert t1 != t2
        assert decode_access_token(t1) == "user-a"
        assert decode_access_token(t2) == "user-b"
