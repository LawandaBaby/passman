"""Криптографические примитивы: получение ключа (scrypt) и шифрование AES-256-GCM."""
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SALT_SIZE = 16
NONCE_SIZE = 12
TAG_SIZE = 16
KEY_SIZE = 32

SCRYPT_N = 2 ** 15
SCRYPT_R = 8
SCRYPT_P = 1


class DecryptError(Exception):
    """Данные повреждены или использован неверный ключ."""


def new_salt() -> bytes:
    return os.urandom(SALT_SIZE)


def derive_key(password: str, salt: bytes, n: int = SCRYPT_N,
               r: int = SCRYPT_R, p: int = SCRYPT_P) -> bytes:
    """Из мастер-пароля и соли получает 256-битный ключ."""
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt, n=n, r=r, p=p,
        maxmem=256 * n * r,
        dklen=KEY_SIZE,
    )


def encrypt(key: bytes, text: str, aad: bytes = b"") -> bytes:
    """Шифрует строку. Результат: nonce (12 байт) + шифртекст с тегом.

    aad привязывает шифртекст к имени поля, поэтому подмена одного
    поля другим в файле БД будет обнаружена при расшифровке.
    """
    nonce = os.urandom(NONCE_SIZE)
    return nonce + AESGCM(key).encrypt(nonce, text.encode("utf-8"), aad)


def decrypt(key: bytes, blob: bytes, aad: bytes = b"") -> str:
    if blob is None or len(blob) < NONCE_SIZE + TAG_SIZE:
        raise DecryptError("Некорректные зашифрованные данные")
    nonce, ciphertext = blob[:NONCE_SIZE], blob[NONCE_SIZE:]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad).decode("utf-8")
    except (InvalidTag, UnicodeDecodeError) as exc:
        raise DecryptError("Неверный ключ или данные повреждены") from exc
