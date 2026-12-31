from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from tms.features.cases.schemas import Step, Title, plain_text

SharedSteps = Annotated[list[Step], Field(min_length=1, max_length=50)]
"""Single steps only: a shared step cannot contain another one."""


class SharedStepCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Title
    steps: SharedSteps


class SharedStepUpdate(BaseModel):
    """Only the fields that are given change."""

    model_config = ConfigDict(extra="forbid")

    revision: int
    """The revision of the shared step the caller started from."""
    name: Title | None = None
    steps: SharedSteps | None = None

    @field_validator("*", mode="before")
    @classmethod
    def no_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Leave the field out to keep it as it is.")
        return value


class SharedStepSummary(BaseModel):
    """A shared step as the library shows it."""

    id: int
    name: str
    step_count: int
    case_count: int
    """Cases whose current version uses it, archived ones included."""
    is_archived: bool
    revision: int
    """Counts every change. Send it with an update."""
    created_by: str
    created_at: datetime
    updated_by: str
    updated_at: datetime


class SharedStepOut(SharedStepSummary):
    steps: list[Step]
    was_used: bool
    """Whether any version of a case ever used it. Then it cannot be deleted."""


class SharedStepUpdated(SharedStepOut):
    updated_cases: int
    """Cases that got a new version."""


class SharedStepSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    archived: bool = False
    q: Annotated[
        str,
        StringConstraints(max_length=200),
        AfterValidator(plain_text),
        Field(description="Words that the name has to contain"),
    ] = ""
    limit: Annotated[int, Field(ge=1, le=100)] = 50
    cursor: Annotated[
        str | None, Field(description="`next_cursor` of the page before, with the same `q`")
    ] = None


class SharedStepPage(BaseModel):
    items: list[SharedStepSummary]
    total: int
    """All shared steps in this list, not only the ones on this page."""
    next_cursor: str | None


class UsingCase(BaseModel):
    key: str
    title: str
    is_archived: bool


class UsingCasePage(BaseModel):
    items: list[UsingCase]
    total: int
    next_cursor: str | None
