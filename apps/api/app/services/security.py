"""Cryptographic utilities for OTPs, session tokens, and event passcodes."""

import hashlib
import hmac
import secrets

import bcrypt

from app.core.config import get_settings


def generate_numeric_otp(length: int = 6) -> str:
    """Generate a cryptographically random numeric OTP (zero-padded)."""
    upper = 10**length
    return f"{secrets.randbelow(upper):0{length}d}"


def hash_otp(email: str, purpose: str, otp: str) -> str:
    """Compute keyed HMAC-SHA256 digest for an OTP scoped to email & purpose."""
    settings = get_settings()
    msg = f"{email.lower().strip()}:{purpose}:{otp}".encode("utf-8")
    return hmac.new(settings.secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_otp_hash(email: str, purpose: str, otp: str, expected_hash: str) -> bool:
    computed = hash_otp(email, purpose, otp)
    return hmac.compare_digest(computed, expected_hash)


def generate_session_token() -> str:
    return secrets.token_urlsafe(48)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_passcode(raw_passcode: str) -> str:
    return bcrypt.hashpw(raw_passcode.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_passcode(raw_passcode: str, hashed_passcode: str) -> bool:
    return bcrypt.checkpw(raw_passcode.encode("utf-8"), hashed_passcode.encode("utf-8"))
