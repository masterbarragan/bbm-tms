"""Shared steps inside test cases: what the case service needs to know about them.

The id of a shared step sits in the JSON of a case version, where no foreign key
protects it. The lock taken here does.
"""

import json
from collections.abc import Iterable
from typing import Any

from sqlalchemy import BigInteger, ColumnElement, any_, case, cast, column, func, literal, select
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, aggregate_order_by
from sqlalchemy.orm import InstrumentedAttribute, Session

from tms.access import Principal, Role, check_again, open_project
from tms.features.cases.models import TestCaseVersion
from tms.features.shared_steps.models import SharedStep

_ENTRIES = func.jsonb_array_elements(TestCaseVersion.steps_json).table_valued(
    column("value", JSONB), name="entry"
)

SHARED_NAMES: ColumnElement[dict[str, str] | None] = (
    select(func.jsonb_object_agg(SharedStep.id, SharedStep.name, type_=JSONB))
    .where(
        SharedStep.project_id == TestCaseVersion.project_id,
        SharedStep.id.in_(
            select(cast(_ENTRIES.c.value["shared_step_id"].astext, BigInteger)).correlate(
                TestCaseVersion
            )
        ),
    )
    .correlate(TestCaseVersion)
    .scalar_subquery()
)
"""The names of the shared steps in a version, by id as text, or None without any.

For a `select` that reads the version in the same statement."""


def uses(shared_step_id: int | InstrumentedAttribute[int]) -> ColumnElement[bool]:
    """Whether a version of a case has the shared step in it. The GIN index answers this."""
    entry = func.jsonb_build_object("shared_step_id", cast(shared_step_id, BigInteger))
    return TestCaseVersion.steps_json.contains(func.jsonb_build_array(entry))


def with_text(shared_step_id: int, steps: list[dict[str, Any]]) -> ColumnElement[Any]:
    """The steps of a version, with this text in every place that has the shared step."""
    entry = (
        func.jsonb_array_elements(TestCaseVersion.steps_json)
        .table_valued(column("value", JSONB), with_ordinality="place", joins_implicitly=True)
        .render_derived(name="old")
    )
    text = cast(literal(json.dumps(steps, ensure_ascii=False)), JSONB)
    new = case(
        (
            cast(entry.c.value["shared_step_id"].astext, BigInteger) == shared_step_id,
            entry.c.value.concat(func.jsonb_build_object("steps", text)),
        ),
        else_=entry.c.value,
    )
    return (
        select(func.jsonb_agg(aggregate_order_by(new, entry.c.place), type_=JSONB))
        .correlate(TestCaseVersion)
        .scalar_subquery()
    )


def hold_shared_steps(
    session: Session, principal: Principal, project_id: int, ids: Iterable[int]
) -> dict[int, SharedStep]:
    """The shared steps with these ids, which stay as they are until the case is saved.

    Several cases can hold the same one at once. Ids that the project does not have
    are missing from the answer. Call it before locking a case: see `lock_project`.
    """
    wanted = sorted(set(ids))
    if not wanted:
        return {}
    open_project(session, principal, project_id, Role.QA_ENGINEER)
    found = session.scalars(
        select(SharedStep)
        .where(
            SharedStep.project_id == project_id,
            SharedStep.id == any_(cast(wanted, ARRAY(BigInteger))),
        )
        .order_by(SharedStep.id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    ).all()
    check_again(session, principal, project_id, Role.QA_ENGINEER)
    return {shared.id: shared for shared in found}
