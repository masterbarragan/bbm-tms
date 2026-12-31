from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from tms.features.cases.schemas import Priority, plain_text

Comment = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2000),
    AfterValidator(plain_text),
    Field(description="Plain text of up to 2,000 characters"),
]
Decision = Literal["comment", "request_changes", "approve"]
Action = Literal["submitted", "commented", "changes_requested", "approved", "withdrawn"]


class ReviewSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    """The current version, as the caller has read it."""
    comment: Comment = ""
    case_created_at: datetime | None = None
    """`created_at` of the case that was read. See `ReviewCreate`."""


class ReviewWithdraw(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_created_at: datetime | None = None
    """`created_at` of the case that was read. See `ReviewCreate`."""


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    """The version the caller has read. A decision has to be about the current one."""
    decision: Decision
    comment: Comment = ""
    """Needed for everything but an approval."""
    case_created_at: datetime | None = None
    """`created_at` of the case that was read. With it, nothing is ever said about another
    case that got the same key after the first one was deleted. Needed for an approval: a
    case nobody has reviewed can still be deleted, and one with its key may be waiting."""


class ReviewOut(BaseModel):
    id: int
    version: int
    action: Action
    comment: str
    by_author: bool
    """The same person or token saved this version."""
    created_by: str
    created_at: datetime


class WaitingCase(BaseModel):
    key: str
    title: str
    priority: Priority
    version: int
    approved_version: int | None
    """The last approved version, or null if there was none."""
    submitted_by: str
    submitted_at: datetime


class ReviewQueue(BaseModel):
    items: list[WaitingCase]
    total: int
    """All waiting cases, not only the ones on this page."""
    next_cursor: str | None
