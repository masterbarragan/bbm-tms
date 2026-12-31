"""Pages that start after sort values, so that rows that come or go cannot shift them."""

import base64
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, false, or_
from sqlalchemy.orm import InstrumentedAttribute

from tms.core.errors import Invalid


@dataclass(frozen=True)
class SortKey:
    column: ColumnElement[Any] | InstrumentedAttribute[Any]
    descending: bool
    read: Callable[[Any], Any]
    """Turns the value from a cursor back into one to compare with."""


def read_text(value: str) -> str:
    # Refuses half of a character, which JSON can hold and the database cannot.
    return value.encode().decode()


def comes_after(
    keys: Sequence[SortKey], columns: Sequence[ColumnElement[Any]], after: Sequence[Any]
) -> ColumnElement[bool]:
    """Later in the order: further in the first value, or the same there and further in the next."""
    result: ColumnElement[bool] = false()
    for key, column, value in reversed(list(zip(keys, columns, after, strict=True))):
        further = column < value if key.descending else column > value
        result = or_(further, and_(column == value, result))
    return result


def write_cursor(fingerprint: str, values: list[Any]) -> str:
    """The `fingerprint` ties it to the filters of the list."""
    plain = [value.isoformat() if isinstance(value, datetime) else value for value in values]
    text = json.dumps([fingerprint, *plain], ensure_ascii=False)
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def read_cursor(cursor: str, fingerprint: str, keys: Sequence[SortKey]) -> list[Any]:
    try:
        stored = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if stored[0] != fingerprint:
            raise ValueError("Made for another search")
        values = [key.read(value) for key, value in zip(keys, stored[1:], strict=True)]
    except (
        ValueError,
        TypeError,
        AttributeError,
        LookupError,
        ArithmeticError,
        RecursionError,
    ) as exc:
        raise Invalid(
            "This cursor does not belong to this search. Start again without it.", field="cursor"
        ) from exc
    return values
