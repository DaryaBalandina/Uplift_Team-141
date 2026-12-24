import hashlib
import hmac
import os

SALT_LENGTH = 16
HASH_LENGTH = 32


def _derive_hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=HASH_LENGTH,
    )


def hash_password(password: str) -> bytes:
    salt = os.urandom(SALT_LENGTH)
    return salt + _derive_hash(password, salt)


def verify_password(password: str, encoded_hash: bytes) -> bool:
    if len(encoded_hash) != SALT_LENGTH + HASH_LENGTH:
        return False

    salt = encoded_hash[:SALT_LENGTH]
    expected_hash = encoded_hash[SALT_LENGTH:]
    candidate_hash = _derive_hash(password, salt)
    return hmac.compare_digest(expected_hash, candidate_hash)
