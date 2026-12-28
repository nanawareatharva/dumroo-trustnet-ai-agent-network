"""Cryptographic primitives: Ed25519 keypairs, canonical JSON hashing, and signatures."""

from __future__ import annotations

import base64
import hashlib
from typing import Any

from canonicaljson import encode_canonical_json
from nacl.exceptions import BadSignatureError
from nacl.signing import SigningKey, VerifyKey


def generate_keypair() -> tuple[str, str]:
    """Generate an Ed25519 keypair and return (private_key_b64, public_key_b64)."""
    signing_key = SigningKey.generate()
    verify_key = signing_key.verify_key
    priv_b64 = base64.b64encode(bytes(signing_key)).decode("ascii")
    pub_b64 = base64.b64encode(bytes(verify_key)).decode("ascii")
    return priv_b64, pub_b64


def compute_agent_id(public_key_b64: str) -> str:
    """Derive a self-certifying agent_id as the first 16 hex chars of sha256(pubkey)."""
    raw_pub = base64.b64decode(public_key_b64.encode("ascii"))
    return hashlib.sha256(raw_pub).hexdigest()[:16]


def key_fingerprint(public_key_b64: str) -> str:
    """Return a short sha256 fingerprint for logging unknown public keys."""
    try:
        raw_pub = base64.b64decode(public_key_b64.encode("ascii"))
        return hashlib.sha256(raw_pub).hexdigest()[:12]
    except Exception:
        return "invalid-key"


def canonical_digest(payload: dict[str, Any]) -> bytes:
    """Compute SHA-256 over canonical JSON (RFC 8785 style) excluding 'signature'."""
    unsigned = {k: v for k, v in payload.items() if k != "signature"}
    canonical_bytes = encode_canonical_json(unsigned)
    return hashlib.sha256(canonical_bytes).digest()


def sign_dict(payload: dict[str, Any], private_key_b64: str) -> str:
    """Sign a dictionary canonically with Ed25519 and return a base64 detached signature."""
    raw_priv = base64.b64decode(private_key_b64.encode("ascii"))
    signing_key = SigningKey(raw_priv)
    digest = canonical_digest(payload)
    signed = signing_key.sign(digest)
    return base64.b64encode(signed.signature).decode("ascii")


def verify_dict(payload: dict[str, Any], signature_b64: str, public_key_b64: str) -> bool:
    """Verify a base64 detached Ed25519 signature over a dictionary."""
    try:
        raw_pub = base64.b64decode(public_key_b64.encode("ascii"))
        raw_sig = base64.b64decode(signature_b64.encode("ascii"))
        verify_key = VerifyKey(raw_pub)
        digest = canonical_digest(payload)
        verify_key.verify(digest, raw_sig)
        return True
    except (BadSignatureError, ValueError, TypeError):
        return False
