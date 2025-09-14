import os
import base64
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

_VERSION = b"v1"          # для будущей миграции формата
_SALT_LEN = 16            # 128-битная соль для KDF
_NONCE_LEN = 12           # 96-битный nonce для AES-GCM
_KEY_LEN = 32             # 256-битный ключ для AES-256-GCM

# Параметры scrypt: баланс между скоростью и стойкостью для интерактивного применения
_SCRYPT_N = 2**15
_SCRYPT_R = 8
_SCRYPT_P = 1

@dataclass(frozen=True)
class KDFParams:
    n: int = _SCRYPT_N
    r: int = _SCRYPT_R
    p: int = _SCRYPT_P

def _derive_key(password: str, salt: bytes, params: KDFParams = KDFParams()) -> bytes:
    if not isinstance(password, str) or not password:
        raise ValueError("password must be non-empty str")
    kdf = Scrypt(salt=salt, length=_KEY_LEN, n=params.n, r=params.r, p=params.p)
    return kdf.derive(password.encode("utf-8"))

def _b64u_encode(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii")

def _b64u_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s.encode("ascii"))

def encrypt(password: str, plaintext: str, *, aad: bytes | None = None) -> str:
    """
    Шифрует строку plaintext по паролю password.
    Возвращает текстовый токен (Base64-url), содержащий версию|соль|nonce|ciphertext.
    """
    if not isinstance(plaintext, str):
        raise ValueError("plaintext must be str")

    salt = os.urandom(_SALT_LEN)
    key = _derive_key(password, salt)
    aes = AESGCM(key)
    nonce = os.urandom(_NONCE_LEN)
    ct = aes.encrypt(nonce, plaintext.encode("utf-8"), aad)

    blob = _VERSION + salt + nonce + ct
    return _b64u_encode(blob)

def decrypt(password: str, token: str, *, aad: bytes | None = None) -> str:
    """
    Дешифрует токен, полученный из encrypt_text(...).
    Бросает ValueError при неверном пароле/токене/аутентификации.
    """
    try:
        blob = _b64u_decode(token)
    except Exception as e:
        raise ValueError("invalid token encoding") from e

    if len(blob) < len(_VERSION) + _SALT_LEN + _NONCE_LEN + 16:
        raise ValueError("invalid token format")

    ver = blob[: len(_VERSION)]
    if ver != _VERSION:
        raise ValueError(f"unsupported token version: {ver!r}")

    off = len(_VERSION)
    salt = blob[off : off + _SALT_LEN]
    off += _SALT_LEN
    nonce = blob[off : off + _NONCE_LEN]
    off += _NONCE_LEN
    ct = blob[off:]

    key = _derive_key(password, salt)
    aes = AESGCM(key)
    try:
        pt = aes.decrypt(nonce, ct, aad)
    except Exception as e:
        raise ValueError("decryption failed (bad password or corrupted token)") from e
    return pt.decode("utf-8")
