"""Argon2id password hashing, bounded so that sign-ins cannot exhaust memory."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from tms.core.errors import TooManyRequests

# OWASP's 19 MiB profile. The library default of 64 MiB is too much for a
# 512 MB Render instance when several people sign in at once.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
_slots = threading.BoundedSemaphore(4)
_WAIT_SECONDS = 5.0


@contextmanager
def _slot() -> Iterator[None]:
    if not _slots.acquire(timeout=_WAIT_SECONDS):
        raise TooManyRequests("Too many sign-ins at once. Try again in a moment.")
    try:
        yield
    finally:
        _slots.release()


def hash_password(password: str) -> str:
    with _slot():
        return _hasher.hash(password)


# Checked when the email is unknown, so the answer takes as long either way.
_DUMMY_HASH = _hasher.hash("not a real password")


def verify_password(password_hash: str | None, password: str) -> bool:
    with _slot():
        try:
            matches = _hasher.verify(password_hash or _DUMMY_HASH, password)
        except VerificationError:
            return False
        return matches and password_hash is not None
