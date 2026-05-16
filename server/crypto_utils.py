import base64
import hashlib
import os


def _derive_key(secret: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", secret.encode(), salt, 100000, dklen=32)


def encrypt(plaintext: str, secret: str) -> str:
    salt = os.urandom(16)
    key = _derive_key(secret, salt)
    plain_bytes = plaintext.encode("utf-8")
    encrypted = bytes(p ^ key[i % 32] for i, p in enumerate(plain_bytes))
    return base64.urlsafe_b64encode(salt + encrypted).decode()


def decrypt(ciphertext: str, secret: str) -> str:
    data = base64.urlsafe_b64decode(ciphertext.encode())
    salt, encrypted = data[:16], data[16:]
    key = _derive_key(secret, salt)
    plain_bytes = bytes(e ^ key[i % 32] for i, e in enumerate(encrypted))
    return plain_bytes.decode("utf-8")
