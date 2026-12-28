import base64
import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt
from cryptography.fernet import Fernet
from app.core.config import get_settings

settings = get_settings()

# Sliding-window rate limit store (Redis-compatible interface; in-memory in demo mode)
_rate_buckets: Dict[str, deque] = defaultdict(deque)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    user_id: str,
    email: str,
    org_id: Optional[str] = None,
    role_slug: Optional[str] = None,
    expires_minutes: Optional[int] = None,
) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": user_id,
        "email": email,
        "org_id": org_id,
        "role": role_slug,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "iss": "privacyguard",
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    # Try local JWT first
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        # Optional Supabase JWT fallback if SUPABASE_JWT_SECRET is configured
        if settings.SUPABASE_JWT_SECRET:
            return jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
            )
        raise


def _get_fernet() -> Fernet:
    raw = settings.CREDENTIALS_ENCRYPTION_KEY
    try:
        decoded = base64.urlsafe_b64decode(raw.encode("utf-8"))
        if len(decoded) == 32:
            return Fernet(raw.encode("utf-8"))
    except Exception:
        pass
    derived = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
    return Fernet(derived)


def encrypt_secret(plaintext: str) -> str:
    f = _get_fernet()
    return f.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    f = _get_fernet()
    return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def key_fingerprint(secret_source: str) -> str:
    return hashlib.sha256(secret_source.encode("utf-8")).hexdigest()[:16]


def generate_api_key() -> tuple[str, str, str]:
    raw_secret = secrets.token_urlsafe(28)
    full_key = f"pg_live_{raw_secret}"
    prefix = full_key[:16]
    key_hash = hash_api_key(full_key)
    return full_key, prefix, key_hash


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def check_rate_limit(identifier: str, limit_per_min: Optional[int] = None) -> tuple[bool, int]:
    limit = limit_per_min or settings.API_RATE_LIMIT_PER_MIN
    now = time.time()
    bucket = _rate_buckets[identifier]
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= limit:
        return False, 0
    bucket.append(now)
    return True, max(0, limit - len(bucket))


def mask_value(value: str, category: str = "") -> str:
    if not value:
        return "[REDACTED]"
    val = str(value).strip()
    cat = category.lower()
    if "@" in val or "email" in cat:
        parts = val.split("@")
        if len(parts) == 2:
            local = parts[0]
            masked_local = (local[0] + "***") if len(local) > 1 else "***"
            domain_parts = parts[1].split(".")
            domain_name = domain_parts[0]
            masked_domain = (domain_name[0] + "***") if len(domain_name) > 1 else "***"
            suffix = "." + ".".join(domain_parts[1:]) if len(domain_parts) > 1 else ""
            return f"{masked_local}@{masked_domain}{suffix}"
    if "phone" in cat or re.match(r"^\+?[\d\s\-()]{7,}$", val):
        digits = re.sub(r"\D", "", val)
        if len(digits) >= 4:
            return f"***-***-{digits[-4:]}"
        return "***-****"
    if "ip" in cat:
        segs = val.split(".")
        if len(segs) == 4:
            return f"{segs[0]}.{segs[1]}.*.*"
    if "financial" in cat or "card" in cat or "iban" in cat or "bank" in cat:
        if len(val) >= 4:
            return f"****-****-{val[-4:]}"
        return "****"
    if len(val) <= 3:
        return "***"
    return f"{val[0]}{'*' * min(6, len(val) - 2)}{val[-1]}"


SENSITIVE_KEYS = {
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "connection_string",
    "email",
    "phone",
    "ssn",
    "card_number",
    "authorization",
    "credential",
}


def redact_payload(data: Any) -> Any:
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            kl = str(k).lower()
            if any(sk in kl for sk in SENSITIVE_KEYS):
                if isinstance(v, str) and "@" in v:
                    out[k] = mask_value(v, "email")
                else:
                    out[k] = "[REDACTED]"
            else:
                out[k] = redact_payload(v)
        return out
    if isinstance(data, list):
        return [redact_payload(item) for item in data[:50]]
    return data


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
