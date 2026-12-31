import unicodedata
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

MAX_NAME = 50
MAX_TAGS_PER_CASE = 20
MAX_BULK_CASES = 500


def clean_tag(value: str) -> str:
    """One way to write a tag, so that "Smoke  Test" and "smoke test" are the same."""
    return unicodedata.normalize("NFC", " ".join(value.split()).lower())


def _tag_name(value: str) -> str:
    if "\x00" in value:
        raise ValueError("This contains a character that cannot be stored.")
    name = clean_tag(value)
    if not name:
        raise ValueError("A tag needs a name.")
    if "," in name:
        raise ValueError("A tag cannot contain a comma.")
    if len(name) > MAX_NAME:
        raise ValueError(f"A tag has at most {MAX_NAME} characters.")
    return name


def _tag_names(names: list[str]) -> list[str]:
    unique = sorted(set(names))
    if len(unique) > MAX_TAGS_PER_CASE:
        raise ValueError(f"Use at most {MAX_TAGS_PER_CASE} tags.")
    return unique


TagName = Annotated[
    str,
    AfterValidator(_tag_name),
    Field(description="1 to 50 characters without commas. Stored in small letters."),
]
TagNames = Annotated[list[TagName], AfterValidator(_tag_names)]
"""Sorted, each name once."""


class TagWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: TagName


class TagOut(BaseModel):
    id: int
    name: str
    case_count: int
    """All cases with this tag, archived ones included."""


class BulkTags(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keys: Annotated[list[str], Field(min_length=1, max_length=MAX_BULK_CASES)]
    add: TagNames = []
    remove: TagNames = []


class BulkResult(BaseModel):
    changed: int
    unchanged: int
    """Cases that had the right tags already. Nothing was written for them."""
