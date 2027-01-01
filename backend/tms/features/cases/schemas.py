import re
from datetime import datetime
from typing import Annotated, Any, Literal, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidatorFunctionWrapHandler,
    WrapValidator,
    field_validator,
)

from tms.features.tags.schemas import TagNames

KEY_FORMAT = (
    "Use letters, numbers and hyphens. Start with a letter, include a hyphen and end with a "
    "number, such as TC-1 or SHOP-T101."
)


def plain_text(value: str) -> str:
    """One way to write a line break. Otherwise saving in a browser looks like a change."""
    if "\x00" in value:
        raise ValueError("This contains a character that cannot be stored.")
    return value.replace("\r\n", "\n").replace("\r", "\n")


def one_line(value: str) -> str:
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
    AfterValidator(plain_text),
    AfterValidator(one_line),
]
Preconditions = Annotated[str, StringConstraints(max_length=5000), AfterValidator(plain_text)]
StepText = Annotated[str, StringConstraints(max_length=2000), AfterValidator(plain_text)]
Priority = Literal["low", "medium", "high", "critical"]
PRIORITIES: tuple[Priority, ...] = get_args(Priority)
"""From the lowest to the highest."""
Kind = Literal["manual", "automated"]
Status = Literal["draft", "active"]
Sort = Literal["relevance", "newest", "updated", "title", "priority"]
TagMatch = Literal["all", "any"]


class Step(BaseModel):
    # A misspelled field would otherwise be dropped without a word.
    model_config = ConfigDict(extra="forbid")

    action: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        AfterValidator(plain_text),
        Field(description="What to do"),
    ]
    data: Annotated[StepText, Field(description="Test data to use")] = ""
    expected: Annotated[StepText, Field(description="What should happen")] = ""


_Ignored = Annotated[Any, Field(description="Ignored. The library has the text.")]


class SharedStepUse(BaseModel):
    """A shared step in the steps of a case, by its id. Its own steps are filled in.

    It may be sent the way it was read, with a name and steps, but only the id counts.
    """

    model_config = ConfigDict(extra="forbid")

    shared_step_id: int
    name: _Ignored = None
    steps: _Ignored = None
    action: _Ignored = None
    data: _Ignored = None
    expected: _Ignored = None


def _one_kind(value: Any, _: ValidatorFunctionWrapHandler) -> Any:
    """Checks a step as the kind it is meant to be, so that a mistake is named only once."""
    if isinstance(value, Step | SharedStepUse):
        return value
    is_shared = isinstance(value, dict) and "shared_step_id" in value
    return (SharedStepUse if is_shared else Step).model_validate(value)


MAX_STEPS = 100
"""In a whole case, with the steps of shared steps."""

StepEntry = Annotated[Step | SharedStepUse, WrapValidator(_one_kind)]
Steps = Annotated[
    list[StepEntry],
    Field(
        max_length=MAX_STEPS,
        description="Steps in order. An entry with only a `shared_step_id` puts in a shared step.",
    ),
]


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
    tags: TagNames = []
    """A name the project does not have yet becomes a new tag."""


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
    tags: TagNames | None = None
    """Replaces the whole list."""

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
    tags: list[str]
    created_by: str
    created_at: datetime
    updated_by: str
    updated_at: datetime


class SharedStepInCase(BaseModel):
    """A shared step with its text as it was when this version was saved."""

    shared_step_id: int
    name: str
    """The name it has now, also in an old version."""
    steps: list[Step]


ReviewStatus = Literal["none", "pending", "changes_requested", "approved"]


class CaseReview(BaseModel):
    """Where the review of a case stands."""

    status: ReviewStatus
    """`approved` is always about the current version."""
    approved_version: int | None
    """The last approved version. The case may have changed since."""
    approved_by: str | None
    approved_at: datetime | None
    approved_by_author: bool
    """The approver also saved that version."""
    submitted_by: str | None
    """This and the next one only while it is waiting."""
    submitted_at: datetime | None
    has_history: bool
    """Something is in its reviews, even if only a comment. It can no longer be deleted."""


class CaseOut(CaseSummary):
    preconditions: str
    steps: list[Step | SharedStepInCase]
    review: CaseReview


SearchText = Annotated[
    str,
    StringConstraints(max_length=200),
    AfterValidator(plain_text),
    Field(
        description="A key or words. All words must match, and the last one may be unfinished. "
        "Similar titles come last."
    ),
]
SearchTags = Annotated[list[str], Field(description="Names of tags")]
SearchMatch = Annotated[
    TagMatch, Field(description="Whether a case needs all of the tags or any of them")
]
SearchSort = Annotated[
    Sort | None,
    Field(description="Left out, it is relevance with `q` and newest without"),
]
SearchCursor = Annotated[
    str | None,
    Field(description="`next_cursor` of the page before, with the same filters and sort"),
]


class CaseFilters(BaseModel):
    """Several values of one field mean any of them. Different fields narrow each other."""

    model_config = ConfigDict(extra="forbid")

    q: SearchText = ""
    tags: SearchTags = []
    tag_match: SearchMatch = "all"
    priority: list[Priority] = []
    kind: list[Kind] = []
    status: list[Status] = []
    archived: bool = False
    sort: SearchSort = None


class CaseSearch(CaseFilters):
    limit: Annotated[int, Field(ge=1, le=100)] = 50
    cursor: SearchCursor = None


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
    steps: list[Step | SharedStepInCase]
