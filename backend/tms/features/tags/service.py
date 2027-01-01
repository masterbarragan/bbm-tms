"""Tags of a project and of its test cases.

Everything here that writes holds the project lock (see `lock_project`), so the
tags and who has them stand still meanwhile.
"""

from collections.abc import Iterable, Mapping

from sqlalchemy import (
    BigInteger,
    ColumnElement,
    Text,
    any_,
    cast,
    delete,
    func,
    insert,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from tms.access import Principal, Role, check_again, lock_project, open_project, require_user
from tms.core import audit
from tms.core.db import flush_or_conflict
from tms.core.errors import Conflict, Invalid, NotFound
from tms.features.cases.models import TestCase
from tms.features.tags.models import Tag, TestCaseTag
from tms.features.tags.schemas import MAX_TAGS_PER_CASE, BulkResult, BulkTags, TagOut

# Sorted like Python sorts, whatever language the database is set to.
_BY_NAME = Tag.name.collate("C")

CASE_TAGS: ColumnElement[list[str]] = func.array(
    select(Tag.name)
    .join(TestCaseTag, TestCaseTag.tag_id == Tag.id)
    .where(TestCaseTag.test_case_id == TestCase.id)
    .order_by(_BY_NAME)
    .correlate(TestCase)
    .scalar_subquery(),
    type_=ARRAY(Text),
)
"""The tag names of a case, for a `select` that reads the case in the same statement."""

_CASE_COUNT = (
    select(func.count())
    .select_from(TestCaseTag)
    .where(TestCaseTag.tag_id == Tag.id)
    .correlate(Tag)
    .scalar_subquery()
)


def list_tags(session: Session, principal: Principal, project_id: int) -> list[TagOut]:
    open_project(session, principal, project_id)
    rows = session.execute(
        select(Tag.id, Tag.name, _CASE_COUNT).where(Tag.project_id == project_id).order_by(_BY_NAME)
    )
    return [TagOut(id=tag_id, name=name, case_count=count) for tag_id, name, count in rows]


def create_tag(session: Session, principal: Principal, project_id: int, name: str) -> TagOut:
    lock_project(session, principal, project_id, Role.QA_ENGINEER)
    tag = Tag(project_id=project_id, name=name)
    session.add(tag)
    _flush_name(session, name)
    _record(session, principal, tag, "tag.create")
    return TagOut(id=tag.id, name=tag.name, case_count=0)


def rename_tag(
    session: Session, principal: Principal, project_id: int, tag_id: int, name: str
) -> TagOut:
    """Every case with the tag shows the new name, and counts as changed."""
    lock_project(session, principal, project_id, Role.QA_LEAD)
    tag = _get(session, project_id, tag_id)
    old = tag.name
    cases = _lock_cases_with(session, principal, tag)
    if name != old:
        tag.name = name
        _flush_name(session, name)
        _record(session, principal, tag, "tag.rename", name={"from": old, "to": name})
        _save_cases(
            session,
            principal,
            project_id,
            {
                case_id: (key, before, sorted(name if item == old else item for item in before))
                for case_id, (key, before) in cases.items()
            },
        )
    return TagOut(id=tag.id, name=name, case_count=len(cases))


def delete_tag(
    session: Session,
    principal: Principal,
    project_id: int,
    tag_id: int,
    *,
    remove_from_cases: bool = False,
) -> None:
    lock_project(session, principal, project_id, Role.QA_LEAD)
    require_user(principal)
    tag = _get(session, project_id, tag_id)
    cases = _lock_cases_with(session, principal, tag)
    if cases and not remove_from_cases:
        have = "1 case has" if len(cases) == 1 else f"{len(cases)} cases have"
        raise Conflict(f"{have} this tag. Confirm that it should be removed from them.")
    session.execute(
        delete(TestCaseTag).where(
            TestCaseTag.project_id == project_id, TestCaseTag.tag_id == tag.id
        )
    )
    _record(session, principal, tag, "tag.delete")
    _save_cases(
        session,
        principal,
        project_id,
        {
            case_id: (key, before, [item for item in before if item != tag.name])
            for case_id, (key, before) in cases.items()
        },
    )
    session.delete(tag)
    session.flush()


def change_many(
    session: Session, principal: Principal, project_id: int, data: BulkTags
) -> BulkResult:
    """Add and remove tags on many cases: on all of them, or on none if one is refused."""
    lock_project(session, principal, project_id, Role.QA_ENGINEER)
    if not data.add and not data.remove:
        raise Invalid("Choose at least one tag to add or remove.", field="add")
    if both := sorted(set(data.add) & set(data.remove)):
        raise Invalid(f"You cannot add and remove {', '.join(both)} at once.", field="remove")

    keys = sorted({key.strip().upper() for key in data.keys})
    rows = session.execute(
        select(TestCase.id, TestCase.key_code, TestCase.is_archived, CASE_TAGS)
        .where(TestCase.project_id == project_id, TestCase.key_code.in_(keys))
        .order_by(TestCase.id)
        .with_for_update(of=TestCase)
    ).all()
    check_again(session, principal, project_id, Role.QA_ENGINEER)
    if missing := sorted(set(keys) - {row.key_code for row in rows}):
        raise NotFound(f"Test case not found: {_some(missing)}. Nothing was changed.")
    if archived := [row.key_code for row in rows if row.is_archived]:
        raise Conflict(f"Archived cases cannot change: {_some(archived)}. Nothing was changed.")

    changes: dict[int, tuple[str, list[str], list[str]]] = {}
    for case_id, key, _, before in rows:
        after = sorted((set(before) | set(data.add)) - set(data.remove))
        if len(after) > MAX_TAGS_PER_CASE:
            raise Invalid(
                f"{key} would have {len(after)} tags. A test case has at most "
                f"{MAX_TAGS_PER_CASE}. Nothing was changed.",
                field="add",
            )
        if after != before:
            changes[case_id] = (key, before, after)
    if changes:
        links = {case_id: (before, after) for case_id, (_, before, after) in changes.items()}
        write_tags(session, principal, project_id, links)
        _save_cases(session, principal, project_id, changes)
    return BulkResult(changed=len(changes), unchanged=len(rows) - len(changes))


def write_tags(
    session: Session,
    principal: Principal,
    project_id: int,
    changes: Mapping[int, tuple[Iterable[str], Iterable[str]]],
) -> None:
    """Set the tags of cases, by case id with the names before and after. New names become tags.

    The caller holds the project lock and the cases, raises their revision and
    writes their audit rows.
    """
    added = {case_id: set(after) - set(before) for case_id, (before, after) in changes.items()}
    removed = {case_id: set(before) - set(after) for case_id, (before, after) in changes.items()}
    names = set[str]().union(*added.values(), *removed.values())
    ids: dict[str, int] = {
        name: tag_id
        for name, tag_id in session.execute(
            select(Tag.name, Tag.id).where(
                Tag.project_id == project_id, Tag.name == any_(cast(list(names), ARRAY(Text)))
            )
        )
    }
    # An import can bring thousands, so any number of them is one statement.
    if new := sorted(names - ids.keys()):
        rows = func.unnest(cast(new, ARRAY(Text))).table_valued("name", with_ordinality="place")
        rows = rows.render_derived(name="new")
        added_names = select(cast(project_id, BigInteger), rows.c.name).order_by(rows.c.place)
        made = {
            tag_id: name
            for tag_id, name in session.execute(
                insert(Tag)
                .from_select(["project_id", "name"], added_names)
                .returning(Tag.id, Tag.name)
            )
        }
        ids |= {name: tag_id for tag_id, name in made.items()}
        audit.record_many(
            session,
            actor_ref=principal.actor_ref,
            project_id=project_id,
            action="tag.create",
            entity_type="tag",
            changes={tag_id: {"name": name} for tag_id, name in made.items()},
        )

    if gone := _pairs(removed, ids):
        session.execute(
            delete(TestCaseTag).where(
                TestCaseTag.project_id == project_id,
                tuple_(TestCaseTag.test_case_id, TestCaseTag.tag_id).in_(_as_rows(gone)),
            )
        )
    if come := _pairs(added, ids):
        columns = ["test_case_id", "tag_id", "project_id"]
        links = _as_rows(come).add_columns(cast(project_id, BigInteger))
        session.execute(insert(TestCaseTag).from_select(columns, links))


def _pairs(names: Mapping[int, set[str]], ids: Mapping[str, int]) -> list[tuple[int, int]]:
    return [(case_id, ids[name]) for case_id, wanted in names.items() for name in sorted(wanted)]


def _as_rows(pairs: list[tuple[int, int]]):  # type: ignore[no-untyped-def]
    """Pairs of case and tag as a query, so that any number of them is one statement."""
    arrays = [cast(list(ids), ARRAY(BigInteger)) for ids in zip(*pairs, strict=True)]
    rows = func.unnest(*arrays).table_valued("case_id", "tag_id").render_derived()
    return select(rows.c.case_id, rows.c.tag_id)


def _lock_cases_with(
    session: Session, principal: Principal, tag: Tag
) -> dict[int, tuple[str, list[str]]]:
    """Every case with the tag, archived ones too: its key and all its tags, by id."""
    rows = session.execute(
        select(TestCase.id, TestCase.key_code, CASE_TAGS)
        .where(
            TestCase.project_id == tag.project_id,
            TestCase.id.in_(select(TestCaseTag.test_case_id).where(TestCaseTag.tag_id == tag.id)),
        )
        .order_by(TestCase.id)
        .with_for_update(of=TestCase)
    ).all()
    check_again(session, principal, tag.project_id, Role.QA_LEAD)
    return {case_id: (key, tags) for case_id, key, tags in rows}


def _save_cases(
    session: Session,
    principal: Principal,
    project_id: int,
    changes: Mapping[int, tuple[str, list[str], list[str]]],
) -> None:
    """Counts a change of tags on each case, by id with its key and the names before and after.

    An editor that is open on one of them then hears of it, and cannot bring an
    old tag back.
    """
    if not changes:
        return
    session.execute(
        update(TestCase)
        .where(
            TestCase.project_id == project_id,
            TestCase.id == any_(cast(list(changes), ARRAY(BigInteger))),
        )
        .values(
            revision=TestCase.revision + 1,
            updated_by_ref=principal.actor_ref,
            updated_at=func.now(),
        )
        .execution_options(synchronize_session=False)
    )
    audit.record_many(
        session,
        actor_ref=principal.actor_ref,
        project_id=project_id,
        action="test_case.update",
        entity_type="test_case",
        changes={
            case_id: {"key": key, "tags": {"from": before, "to": after}}
            for case_id, (key, before, after) in changes.items()
        },
    )


def _get(session: Session, project_id: int, tag_id: int) -> Tag:
    tag = session.scalar(
        select(Tag)
        .where(Tag.project_id == project_id, Tag.id == tag_id)
        .execution_options(populate_existing=True)
    )
    if tag is None:
        raise NotFound("Tag not found.")
    return tag


def _flush_name(session: Session, name: str) -> None:
    flush_or_conflict(
        session,
        "uq_tags_project_id_name",
        f"This project already has the tag {name}.",
        field="name",
    )


def _some(keys: list[str]) -> str:
    more = f" and {len(keys) - 5} more" if len(keys) > 5 else ""
    return ", ".join(keys[:5]) + more


def _record(
    session: Session, principal: Principal, tag: Tag, action: str, **changes: object
) -> None:
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=tag.project_id,
        action=action,
        entity_type="tag",
        entity_id=tag.id,
        changes={"name": tag.name, **changes},
    )
