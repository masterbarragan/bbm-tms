import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

KEY_FORMAT = (
    "Use letters, numbers and hyphens. Start with a letter, include a hyphen and end with a "
    "number, such as TC-1 or SHOP-T101."
)


def _plain_text(value: str) -> str:
    """One way to write a line break. Otherwise saving in a browser looks like a change."""
    if "\x00" in value:
        raise ValueError("This contains a character that cannot be stored.")
    return value.replace("\r\n", "\n").replace("\r", "\n")


def _one_line(value: str) -> str:
    return re.sub(r"\s*\n\s*", " ", value)


def _case_key(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*-[A-Za-z0-9-]*[0-9]", value):
        raise ValueError(KEY_FORMAT)
    return value.upper()


# StringConstraints come first: after a validator, pydantic checks the length
# before it strips, and text of only spaces gets through.
CaseKey = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=50),
    AfterValidator(_case_key),
    Field(description=KEY_FORMAT),
]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(_plain_text),
    AfterValidator(_one_line),
]
Preconditions = Annotated[str, StringConstraints(max_length=5000), AfterValidator(_plain_text)]
StepText = Annotated[str, StringConstraints(max_length=2000), AfterValidator(_plain_text)]
Priority = Literal["low", "medium", "high", "critical"]
Kind = Literal["manual", "automated"]
Status = Literal["draft", "active"]


class Step(BaseModel):
    # A misspelled field would otherwise be dropped without a word.
    model_config = ConfigDict(extra="forbid")

    action: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        AfterValidator(_plain_text),
        Field(description="What to do"),
    ]
    data: Annotated[StepText, Field(description="Test data to use")] = ""
    expected: Annotated[StepText, Field(description="What should happen")] = ""


Steps = Annotated[list[Step], Field(max_length=100)]


class CaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: CaseKey | None = None
    """Left out, the case gets the next free key, such as TC-1."""
    title: Title
    preconditions: Preconditions = ""
    steps: Steps = []
    priority: Priority = "medium"
    kind: Kind = "manual"
    status: Status = "draft"


class CaseUpdate(BaseModel):
    """Only the fields that are given change."""

    model_config = ConfigDict(extra="forbid")

    revision: int
    """The revision of the case the caller started from."""
    title: Title | None = None
    preconditions: Preconditions | None = None
    steps: Steps | None = None
    priority: Priority | None = None
    kind: Kind | None = None
    status: Status | None = None

    @field_validator("*", mode="before")
    @classmethod
    def no_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Leave the field out to keep it as it is.")
        return value


class CaseSummary(BaseModel):
    """A case as the list shows it."""

    key: str
    title: str
    priority: Priority
    kind: Kind
    status: Status
    is_archived: bool
    version: int
    """Counts changes to the title, preconditions and steps."""
    revision: int
    """Counts every change. Send it with an update."""
    created_by: str
    created_at: datetime
    updated_by: str
    updated_at: datetime


class CaseOut(CaseSummary):
    preconditions: str
    steps: list[Step]


class CasePage(BaseModel):
    items: list[CaseSummary]
    total: int
    """All cases in this list, not only the ones on this page."""
    next_cursor: str | None


class VersionSummary(BaseModel):
    version: int
    title: str
    created_by: str
    created_at: datetime


class VersionOut(VersionSummary):
    preconditions: str
    steps: list[Step]
