"""Finding test cases: the plain list, and the search with words, filters and sorting."""

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Double, case, cast, false, func, or_, select, true
from sqlalchemy.orm import InstrumentedAttribute, Session

from tms.access import Principal, open_project
from tms.actors import actor_names
from tms.core.errors import Invalid
from tms.core.paging import SortKey, comes_after, read_cursor, read_text, write_cursor
from tms.core.words import plain_words
from tms.features.cases.models import TestCase
from tms.features.cases.schemas import PRIORITIES, CaseFilters, CasePage, CaseSearch, Sort
from tms.features.cases.service import authors, summary
from tms.features.tags.models import Tag, TestCaseTag
from tms.features.tags.schemas import clean_tag
from tms.features.tags.service import CASE_TAGS

SIMILAR_ENOUGH = 0.5
"""How much of a mistyped text has to fit a title, from 0 to 1.

"chekout" fits "Go through the checkout" with 0.55, and "pay" fits "play" with
0.29. With less than 0.5, one right word out of two would often be enough.
"""


NEWEST = SortKey(TestCase.id, True, int)


def list_cases(
    session: Session,
    principal: Principal,
    project_id: int,
    *,
    archived: bool = False,
    limit: int = 50,
    cursor: int | None = None,
) -> CasePage:
    """Newest first. The cursor is the id of the last case the caller has.

    Ids never move, so cases that come or go meanwhile cannot shift a page.
    """
    open_project(session, principal, project_id)
    in_list = [TestCase.project_id == project_id, TestCase.is_archived.is_(archived)]
    after = None if cursor is None else [cursor]
    page, last = _read_page(session, in_list, [NEWEST], after, limit)
    return page.model_copy(update={"next_cursor": str(last[0]) if last else None})


def search_cases(
    session: Session, principal: Principal, project_id: int, search: CaseSearch
) -> CasePage:
    open_project(session, principal, project_id)
    conditions, keys, sort = find_cases(session, project_id, search)
    fingerprint = _fingerprint(project_id, search, search.q.strip(), sort)
    after = read_cursor(search.cursor, fingerprint, keys) if search.cursor is not None else None
    page, last = _read_page(session, conditions, keys, after, search.limit)
    cursor = write_cursor(fingerprint, last) if last else None
    return page.model_copy(update={"next_cursor": cursor})


def find_cases(
    session: Session, project_id: int, search: CaseFilters
) -> tuple[list[ColumnElement[bool]], Sequence[SortKey], Sort]:
    """Which cases fit, and their order. An export uses it too, so it has the same cases."""
    text = search.q.strip()
    sort: Sort = search.sort or ("relevance" if text else "newest")
    if sort == "relevance" and not text:
        raise Invalid("Sorting by relevance needs words to search for.", field="sort")

    conditions = [
        TestCase.project_id == project_id,
        TestCase.is_archived.is_(search.archived),
        *_in_fields(search),
        *_with_tags(project_id, search),
    ]
    relevance: list[SortKey] = []
    if text:
        found, relevance = _with_words(text)
        conditions.append(found)
        # Only for this transaction. The index is asked with this limit.
        session.execute(
            select(
                func.set_config("pg_trgm.word_similarity_threshold", str(SIMILAR_ENOUGH), true())
            )
        )
    return conditions, relevance if sort == "relevance" else _SORTS[sort], sort


_SORTS: dict[Sort, list[SortKey]] = {
    "newest": [NEWEST],
    "updated": [SortKey(TestCase.updated_at, True, datetime.fromisoformat), NEWEST],
    # "C" sorts the same on every server. The text has no capitals or accents.
    "title": [SortKey(TestCase.search_title.collate("C"), False, read_text), NEWEST],
    "priority": [
        SortKey(
            case({name: rank for rank, name in enumerate(PRIORITIES)}, value=TestCase.priority),
            True,
            int,
        ),
        NEWEST,
    ],
}


def _in_fields(search: CaseFilters) -> list[ColumnElement[bool]]:
    chosen: list[tuple[InstrumentedAttribute[str], Sequence[str]]] = [
        (TestCase.priority, search.priority),
        (TestCase.kind, search.kind),
        (TestCase.status, search.status),
    ]
    return [column.in_(values) for column, values in chosen if values]


def _with_tags(project_id: int, search: CaseFilters) -> list[ColumnElement[bool]]:
    names = {clean_tag(name) for name in search.tags}
    if not names:
        return []
    tagged = (
        select(TestCaseTag.test_case_id)
        .join(Tag, Tag.id == TestCaseTag.tag_id)
        .where(Tag.project_id == project_id, Tag.name.in_(names))
    )
    if search.tag_match == "all":
        tagged = tagged.group_by(TestCaseTag.test_case_id).having(func.count() == len(names))
    return [TestCase.id.in_(tagged)]


def _with_words(text: str) -> tuple[ColumnElement[bool], list[SortKey]]:
    """What fits the typed text, and the order: the kind of match, then how good it is."""
    words = plain_words(text).split()
    if not words:  # Only punctuation, which nothing is found by.
        return false(), [NEWEST]
    key = text.upper()
    # Do not make PostgreSQL look for a key that cannot exist.
    starts_key = (
        TestCase.key_code.startswith(key) if re.fullmatch(r"[A-Z][A-Z0-9-]*", key) else false()
    )
    # The words hold only letters and numbers, so none of them can be an operator.
    # The last one may be unfinished.
    everywhere = " & ".join([*words[:-1], f"{words[-1]}:*"])
    in_title = " & ".join([*(f"{word}:A" for word in words[:-1]), f"{words[-1]}:*A"])
    has_words = TestCase.search_vector.bool_op("@@")(func.to_tsquery("simple", everywhere))
    has_in_title = TestCase.search_vector.bool_op("@@")(func.to_tsquery("simple", in_title))
    title = " ".join(words)
    is_similar = TestCase.search_title.bool_op("%>")(title)

    kind = case(
        (TestCase.key_code == key, 0), (starts_key, 1), (has_in_title, 2), (has_words, 3), else_=4
    )
    rank = func.ts_rank(TestCase.search_vector, func.to_tsquery("simple", everywhere))
    score = case(
        (starts_key, 1.0 / func.length(TestCase.key_code)),
        (has_words, cast(rank, Double)),
        else_=cast(func.word_similarity(title, TestCase.search_title), Double),
    )
    return or_(starts_key, has_words, is_similar), [
        SortKey(kind, False, int),
        SortKey(score, True, float),
        NEWEST,
    ]


def _read_page(
    session: Session,
    conditions: Sequence[ColumnElement[bool]],
    keys: Sequence[SortKey],
    after: Sequence[Any] | None,
    limit: int,
) -> tuple[CasePage, list[Any] | None]:
    """One page with the total, and the sort values of its last case if there are more.

    One statement reads all of it, so the total, the cases and their tags are from
    the same moment. A page starts after sort values and not after a number of
    rows, so cases that come or go meanwhile cannot shift it.
    """
    columns = [key.column.label(f"sort_{number}") for number, key in enumerate(keys)]
    matches = select(TestCase.id.label("case_id"), *columns).where(*conditions).cte("matches")
    values = [matches.c[column.name] for column in columns]
    order = [
        value.desc() if key.descending else value.asc()
        for key, value in zip(keys, values, strict=True)
    ]
    on_page = select(matches).order_by(*order).limit(limit + 1)
    if after is not None:
        on_page = on_page.where(comes_after(keys, values, after))
    page = on_page.subquery("page")
    total = select(func.count().label("total")).select_from(matches).subquery("total")
    rows = session.execute(
        # The total is there even if the page has no case.
        select(total.c.total, TestCase, CASE_TAGS, *(page.c[column.name] for column in columns))
        .select_from(total)
        .outerjoin(page, true())
        .outerjoin(TestCase, TestCase.id == page.c.case_id)
        .order_by(
            *(
                page.c[column.name].desc() if key.descending else page.c[column.name].asc()
                for key, column in zip(keys, columns, strict=True)
            )
        )
    ).all()
    found = [row for row in rows if row[1] is not None]
    shown = found[:limit]
    names = actor_names(session, authors(*(row[1] for row in shown)))
    items = [summary(row[1], names, row[2]) for row in shown]
    last = list(shown[-1][3:]) if len(found) > limit else None
    return CasePage(items=items, total=rows[0][0], next_cursor=None), last


def _fingerprint(project_id: int, search: CaseSearch, text: str, sort: Sort) -> str:
    """Ties a cursor to its filters. The order in which they are given makes no difference."""
    parts = [
        project_id,
        text,
        sorted({clean_tag(name) for name in search.tags}),
        search.tag_match,
        *(sorted(set(values)) for values in (search.priority, search.kind, search.status)),
        search.archived,
        sort,
    ]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]
