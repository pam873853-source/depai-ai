"""Keamanan: hashing password (Argon2id), token sesi, CSRF, dan enkripsi API key (AES-256-GCM)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes

from .config import settings

log = logging.getLogger("depai.security")
_ph = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)


# ---------- Password ----------
def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(hashed: str, password: str) -> bool:
    try:
        return _ph.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problems(password: str, min_len: int = 8) -> str | None:
    if len(password) < min_len:
        return f"Password minimal {min_len} karakter"
    if len(password) > 256:
        return "Password terlalu panjang"
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password harus mengandung huruf dan angka"
    return None


# ---------- Token ----------
def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def safe_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


# ---------- Enkripsi API key ----------
def _master_bytes() -> bytes:
    raw = settings.master_key
    if not raw:
        if not settings.is_dev:
            raise RuntimeError("DEPAI_MASTER_KEY wajib diisi di production")
        # Mode development: kunci dibuat sekali & disimpan di storage agar data tetap bisa didekripsi.
        p = settings.storage_dir / ".dev_master_key"
        if not p.exists():
            p.write_text(base64.urlsafe_b64encode(os.urandom(32)).decode())
            os.chmod(p, 0o600)
            log.warning("DEPAI_MASTER_KEY kosong — memakai kunci development di %s", p)
        raw = p.read_text().strip()
    try:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        if len(key) == 32:
            return key
    except Exception:  # noqa: BLE001
        pass
    # Bukan base64 32-byte: turunkan dengan HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"depai-ai", info=b"master").derive(raw.encode())


def _data_key(purpose: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"depai-ai-v1", info=purpose.encode()).derive(_master_bytes())


def encrypt_secret(plaintext: str, aad: str) -> bytes:
    """Format: b'v1' + nonce(12) + ciphertext. AAD mengikat ciphertext ke user+provider."""
    nonce = os.urandom(12)
    ct = AESGCM(_data_key("provider-keys")).encrypt(nonce, plaintext.encode(), aad.encode())
    return b"v1" + nonce + ct


def decrypt_secret(blob: bytes, aad: str) -> str:
    blob = bytes(blob)
    if blob[:2] != b"v1":
        raise ValueError("Format ciphertext tidak dikenal")
    nonce, ct = blob[2:14], blob[14:]
    return AESGCM(_data_key("provider-keys")).decrypt(nonce, ct, aad.encode()).decode()


def mask_key(key: str) -> str:
    key = key.strip()
    if len(key) <= 8:
        return "••••"
    return f"{key[:4]}••••{key[-4:]}"


_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{6})[A-Za-z0-9_\-]+")


def redact(text: str) -> str:
    """Hilangkan pola API key dari teks sebelum ditulis ke log / pesan error."""
    return _SECRET_RE.sub(r"\1…[redacted]", text or "")


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        return True
