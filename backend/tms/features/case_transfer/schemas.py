from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from tms.features.cases.schemas import CaseFilters, Kind, Priority, Status, plain_text

IMPORT_PATHS = r"/api/v1/projects/([0-9]{1,18})/test-cases/import(?:/preview)?"
"""The only routes that take more than `MAX_BODY_BYTES`, and only with POST."""

Format = Literal["csv", "json"]
Separator = Literal["comma", "semicolon"]
Layout = Literal["tms", "qase", "other"]
Outcome = Literal["new", "changed", "unchanged", "error"]
Target = Literal[
    "key",
    "title",
    "preconditions",
    "priority",
    "kind",
    "status",
    "tags",
    "tag",
    "suite",
    "step",
    "action",
    "data",
    "expected",
]
"""Where a column can go. `tag` adds a tag with the name of the column, `step` is the number of
a step, and `suite` is the path of a Qase suite as a tag."""
Listed = Literal["priority", "kind", "status"]
"""The fields that take one of a few values."""


MAX_COLUMNS = 500
MAX_MEANINGS = 1000


def at_most(number: int) -> BeforeValidator:
    """Counts the entries before they are checked. A file has room for a million wrong ones,
    and one error for each takes more memory than the server has."""

    def check(value: Any) -> Any:
        if isinstance(value, dict) and len(value) > number:
            raise ValueError(f"At most {number:,} entries are possible here.")
        return value

    return BeforeValidator(check)


Words = at_most(MAX_MEANINGS)


class _FewFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def no_flood_of_fields(cls, value: Any) -> Any:
        if isinstance(value, dict) and len(value) > 20:
            raise ValueError("There are too many fields.")
        return value


class Values(_FewFields):
    """What the words of the file mean, by field."""

    priority: Annotated[dict[str, Priority], Words] = {}
    kind: Annotated[dict[str, Kind], Words] = {}
    status: Annotated[dict[str, Status], Words] = {}

    def of(self, field: Listed) -> dict[str, str]:
        return dict(getattr(self, field))


class Mapping(_FewFields):
    columns: Annotated[dict[str, Target], at_most(MAX_COLUMNS)] = {}
    """By the name of the column. One that is not here is not imported."""
    values: Values = Values()
    key_prefix: Annotated[str, StringConstraints(strip_whitespace=True, max_length=48)] = ""
    """Goes in front of keys that are plain numbers, such as `SHOP-` for `12`."""


class ImportFile(_FewFields):
    file_name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
        AfterValidator(plain_text),
    ]
    format: Format
    content: str
    """The text of the file."""
    mapping: Mapping | None = None
    """Left out, the suggested one is used. Only for CSV."""


class ImportRequest(ImportFile):
    preview_hash: Annotated[str, StringConstraints(max_length=100)]
    """From the preview. What it promised is what happens, or nothing does."""
    skip_errors: bool = False


class Column(BaseModel):
    name: str
    samples: list[str]


class UnknownValue(BaseModel):
    """A word in the file that is not one of the TMS."""

    field: Listed
    value: str
    cases: int
    meaning: str | None
    """What the mapping says it means. Without one, the cases that have it are errors."""


class ColumnUse(BaseModel):
    name: str
    cases: int


class SuiteTag(BaseModel):
    """A suite whose path cannot be a tag as it is."""

    path: str
    tag: str
    cases: int


class RowError(BaseModel):
    row: int
    message: str


class CasePlan(BaseModel):
    row: int
    """Counted as a spreadsheet does. The header is row 1. In JSON, the number of the case."""
    key: str | None
    """None if the case gets an automatic one."""
    title: str
    steps: int
    """How many it has after the import, also if the file says nothing about them. For a case
    with errors, how many are in the file."""
    outcome: Outcome
    changes: list[str]
    """The fields that change in a case that exists."""
    notes: list[str]
    errors: list[RowError]


class Counts(BaseModel):
    new: int = 0
    changed: int = 0
    unchanged: int = 0
    error: int = 0


class Preview(BaseModel):
    layout: Layout
    columns: list[Column]
    mapping: Mapping
    """The one that was used."""
    needs_title: bool
    """No column goes to the title yet, so nothing else could be checked."""
    unknown_values: list[UnknownValue]
    unused_columns: list[ColumnUse]
    """Columns with content that will not be imported."""
    suite_tags: list[SuiteTag]
    """The suites whose tag is not simply their path."""
    suite_rows: int
    """Rows of a Qase export that are suites, not cases."""
    skipped_rows: int
    """Other rows without a key, title and steps."""
    counts: Counts
    warnings: list[str]
    without_key: int
    """New cases that get an automatic key. Another import of the file creates them again."""
    cases: list[CasePlan]
    preview_hash: str


class SkippedCase(BaseModel):
    row: int
    key: str | None
    title: str
    errors: list[RowError]


class ImportResult(BaseModel):
    created: int
    updated: int
    unchanged: int
    errors: int
    skipped: list[SkippedCase]
    """The cases with errors."""


class ExportFilters(CaseFilters):
    """The same as for the search, without pages."""

    format: Annotated[Format, Field(description="The kind of file")]
    separator: Annotated[
        Separator,
        Field(description="What separates the cells of a CSV file. JSON has none."),
    ] = "comma"
