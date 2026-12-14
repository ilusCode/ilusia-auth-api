"""
Password hashes and session tokens, in the same format as the Ilusia service
(ilusia_sales_manager/server/auth.mjs), so the users and sessions it made keep working here, and
the other way round.

- Hash: `scrypt$32768$8$1$<salt>$<hash>`, salt and hash in base64url without padding.
- Session token: 32 random bytes in base64url; only its SHA-256, in base64url, is stored.
"""

import asyncio
import base64
import hashlib
import hmac
import secrets
import threading

from app.core.js import js_length, js_slice

MIN_PASSWORD = 8
MAX_PASSWORD = 200
# scrypt cost: about 50 ms per attempt, which slows down guessing. It needs 32 MB of memory.
N, R, P = 2**15, 8, 1
MAX_MEMORY = 64 * 1024 * 1024
KEY_LENGTH = 32
# At most this many hashes at once, so many attempts together cannot use up the memory.
_hashing = threading.BoundedSemaphore(4)


def _node_utf8(text: str) -> bytes:
    """The bytes Node gives a string: a lone surrogate, which JSON allows, becomes U+FFFD."""
    units = text.encode("utf-16-le", "surrogatepass")
    return units.decode("utf-16-le", "replace").encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def valid_password(password: object) -> bool:
    """Whether a password is long enough, and not too long, to be accepted."""
    return isinstance(password, str) and MIN_PASSWORD <= js_length(password) <= MAX_PASSWORD


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int, length: int) -> bytes:
    data = _node_utf8(password)
    with _hashing:
        return hashlib.scrypt(data, salt=salt, n=n, r=r, p=p, maxmem=MAX_MEMORY, dklen=length)


async def _derive(password: str, salt: bytes, n: int, r: int, p: int, length: int) -> bytes:
    return await asyncio.to_thread(_scrypt, password, salt, n, r, p, length)


async def hash_password(password: str) -> str:
    """The password itself is never kept."""
    if not valid_password(password):
        raise ValueError(
            f"The password must have between {MIN_PASSWORD} and {MAX_PASSWORD} characters."
        )
    salt = secrets.token_bytes(16)
    derived = await _derive(password, salt, N, R, P, KEY_LENGTH)
    return "$".join(["scrypt", str(N), str(R), str(P), _b64(salt), _b64(derived)])


# A hash no password matches, to take the same time when the user does not exist.
NO_PASSWORD = "$".join(["scrypt", str(N), str(R), str(P), _b64(bytes(16)), _b64(bytes(KEY_LENGTH))])


async def verify_password(password: object, stored: str) -> bool:
    """Whether it is the password of that hash, taking the same time whatever it is."""
    parts = str(stored).split("$")
    if len(parts) != 6 or parts[0] != "scrypt" or not isinstance(password, str):
        return False
    _, n, r, p, salt, expected_b64 = parts
    if not salt or not expected_b64:
        return False
    try:
        expected = _unb64(expected_b64)
        cost = int(n), int(r), int(p)
        actual = await _derive(
            js_slice(password, MAX_PASSWORD + 1), _unb64(salt), *cost, len(expected)
        )
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


def new_token() -> str:
    """A new session token: random, and only its hash is stored."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """What is stored of a token, so a copy of the database cannot be used to sign in."""
    return _b64(hashlib.sha256(_node_utf8(str(token))).digest())
