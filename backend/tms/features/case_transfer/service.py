"""Bringing test cases in from a file, and out into one."""

import csv
import hashlib
import json
from collections.abc import Iterable
from io import StringIO
from typing import Any

from sqlalchemy import Text, any_, cast, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from tms.access import Principal, Role, check_again, lock_project, open_project
from tms.core import audit
from tms.core.errors import (
    UNSTORABLE,
    Conflict,
    IdempotencyKeyReused,
    Invalid,
    PayloadTooLarge,
    PreviewOutdated,
)
from tms.features.case_transfer import layouts
from tms.features.case_transfer.models import ImportJob
from tms.features.case_transfer.planning import Plan, make_plan
from tms.features.case_transfer.reading import (
    JSON_NAME,
    JSON_VERSION,
    FileContent,
    Table,
    read_csv,
    read_json,
)
from tms.features.case_transfer.schemas import (
    Column,
    ExportFilters,
    ImportFile,
    ImportRequest,
    ImportResult,
    Layout,
    Mapping,
    Preview,
    Separator,
    SkippedCase,
)
from tms.features.cases.models import TestCase, TestCaseVersion
from tms.features.cases.search import find_cases
from tms.features.cases.service import OF_CASE, all_steps, create_many, update_many
from tms.features.projects.models import Project
from tms.features.tags.service import CASE_TAGS

MAX_IDEMPOTENCY_KEY = 200


class _OpenFile:
    """The file with the mapping that is used for it."""

    def __init__(self, file: ImportFile) -> None:
        self.layout: Layout = "tms"
        self.columns: list[Column] = []
        self.content = FileContent(cases=[])
        self.needs_title = False
        if file.format == "json":
            if file.mapping is not None and file.mapping != Mapping():
                raise Invalid("A JSON file has no columns to choose.", field="mapping")
            self.mapping = Mapping()
            self.content = read_json(file.content)
            return
        table = Table(file.content)
        self.layout = table.layout
        self.columns = table.columns()
        numbers = {
            column.name
            for column in self.columns
            if column.samples and all(sample.isdecimal() for sample in column.samples)
        }
        suggested = layouts.suggest(table.layout, table.names, file.file_name, numbers)
        self.mapping = suggested if file.mapping is None else file.mapping
        # Someone still has to see the columns, to choose the one with the title.
        self.needs_title = file.mapping is None and "title" not in suggested.columns.values()
        if not self.needs_title:
            self.content = read_csv(table, self.mapping)


def _check_size(file: ImportFile, max_bytes: int) -> int:
    try:
        size = len(file.content.encode())
        if file.mapping:
            json.dumps(file.mapping.model_dump(), ensure_ascii=False).encode()
    except UnicodeEncodeError as exc:  # Half of a character, which JSON can hold.
        raise Invalid(UNSTORABLE) from exc
    if size > max_bytes:
        raise PayloadTooLarge(
            f"The file is larger than the limit of {max_bytes / 1024 / 1024:g} MB. "
            "Split it into smaller files.",
            field="content",
        )
    return size


def preview(
    session: Session, principal: Principal, project_id: int, file: ImportFile, max_bytes: int
) -> Preview:
    """What importing the file would do. It writes nothing."""
    open_project(session, principal, project_id, Role.QA_LEAD)
    _check_size(file, max_bytes)
    opened = _OpenFile(file)
    plan = make_plan(session, project_id, opened.content)
    return Preview(
        layout=opened.layout,
        columns=opened.columns,
        mapping=opened.mapping,
        needs_title=opened.needs_title,
        unknown_values=opened.content.unknown_values,
        unused_columns=opened.content.unused_columns,
        suite_tags=opened.content.suite_tags,
        suite_rows=opened.content.suite_rows,
        skipped_rows=opened.content.skipped_rows,
        counts=plan.counts,
        warnings=plan.warnings,
        without_key=plan.without_key,
        cases=plan.cases,
        preview_hash=_preview_hash(file, opened, plan),
    )


def _preview_hash(file: ImportFile, opened: _OpenFile, plan: Plan) -> str:
    """The server keeps no previews. It makes the plan again and compares this."""
    content = hashlib.sha256(file.content.encode()).hexdigest()
    suites = [item.model_dump() for item in opened.content.suite_tags]
    parts = [file.format, content, opened.mapping.model_dump(mode="json"), suites, plan.digest]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def import_cases(
    session: Session,
    principal: Principal,
    project_id: int,
    file: ImportRequest,
    idempotency_key: str | None,
    max_bytes: int,
) -> ImportResult:
    """Do what the preview promised, all of it or nothing.

    The project lock makes imports take turns. A request that is sent twice at the same
    moment waits here and then finds what the first one did.
    """
    open_project(session, principal, project_id, Role.QA_LEAD)
    key = (idempotency_key or "").strip()
    if not key or len(key) > MAX_IDEMPOTENCY_KEY or "\x00" in key:
        raise Invalid(
            f"Send an Idempotency-Key header with 1 to {MAX_IDEMPOTENCY_KEY} characters.",
            field="Idempotency-Key",
        )
    size = _check_size(file, max_bytes)
    request_hash = hashlib.sha256(
        json.dumps(file.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    if done := _find_job(session, project_id, key, request_hash):
        return done
    # Before the lock, because others wait for that.
    opened = _OpenFile(file)

    project = lock_project(session, principal, project_id, Role.QA_LEAD).project
    if done := _find_job(session, project_id, key, request_hash):
        return done
    _lock_cases(session, principal, project_id, opened.content)
    plan = make_plan(session, project_id, opened.content)
    if _preview_hash(file, opened, plan) != file.preview_hash:
        raise PreviewOutdated(
            "The test cases changed since the preview, or the file or its mapping did. "
            "Nothing was imported. Look at a new preview first."
        )
    if plan.counts.error and not file.skip_errors:
        what = "1 test case has" if plan.counts.error == 1 else f"{plan.counts.error} cases have"
        raise Conflict(f"{what} errors. Confirm that the others should be imported without them.")
    result = _result(plan)
    job = ImportJob(
        project_id=project_id,
        idempotency_key=key,
        request_hash=request_hash,
        file_name=file.file_name,
        format=file.format,
        size_bytes=size,
        created_count=result.created,
        updated_count=result.updated,
        unchanged_count=result.unchanged,
        error_count=result.errors,
        result_json=result.model_dump(mode="json"),
        created_by_ref=principal.actor_ref,
    )
    session.add(job)
    session.flush()
    _apply(session, principal, project, plan, job)
    return result


def _find_job(
    session: Session, project_id: int, key: str, request_hash: str
) -> ImportResult | None:
    job = session.scalar(
        select(ImportJob).where(
            ImportJob.project_id == project_id, ImportJob.idempotency_key == key
        )
    )
    if job is None:
        return None
    if job.request_hash != request_hash:
        raise IdempotencyKeyReused(
            "This Idempotency-Key was used for another import. Use a new one."
        )
    return ImportResult.model_validate(job.result_json)


def _lock_cases(
    session: Session, principal: Principal, project_id: int, content: FileContent
) -> None:
    """Whoever saves one of these cases finishes first, and the plan then sees it."""
    keys = [case.key for case in content.cases if case.key and not case.errors]
    found = select(TestCase.id).where(
        TestCase.project_id == project_id, TestCase.key_code == any_(cast(keys, ARRAY(Text)))
    )
    session.execute(found.order_by(TestCase.id).with_for_update())
    check_again(session, principal, project_id, Role.QA_LEAD)


def _result(plan: Plan) -> ImportResult:
    return ImportResult(
        created=plan.counts.new,
        updated=plan.counts.changed,
        unchanged=plan.counts.unchanged,
        errors=plan.counts.error,
        skipped=[
            SkippedCase(row=case.row, key=case.key, title=case.title, errors=case.errors)
            for case in plan.cases
            if case.outcome == "error"
        ],
    )


def _apply(
    session: Session, principal: Principal, project: Project, plan: Plan, job: ImportJob
) -> None:
    source = {"import_job": job.id}
    for change in plan.changes.values():
        change.log.update(source)
    update_many(session, principal, project.id, plan.changes)
    # Someone corrects those later, and expects their keys to be free.
    skipped = {case.key for case in plan.cases if case.outcome == "error" and case.key}
    create_many(session, principal, project, plan.new, source, avoid=skipped)
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=project.id,
        action="test_case.import",
        entity_type="import_job",
        entity_id=job.id,
        changes={
            "file_name": job.file_name,
            "created": job.created_count,
            "updated": job.updated_count,
            "unchanged": job.unchanged_count,
            "errors": job.error_count,
        },
    )
    session.flush()


# Export


def export_cases(
    session: Session, principal: Principal, project_id: int, filters: ExportFilters
) -> tuple[str, str]:
    """The name of the file and its text, with the cases that the list shows for these filters."""
    project = open_project(session, principal, project_id).project
    conditions, order, _ = find_cases(session, project_id, filters)
    query = (
        select(
            TestCase.key_code,
            TestCase.title,
            TestCaseVersion.preconditions,
            TestCase.priority,
            TestCase.kind,
            TestCase.status,
            CASE_TAGS,
            TestCaseVersion.steps_json,
        )
        .join(
            TestCaseVersion,
            OF_CASE & (TestCaseVersion.version == TestCase.current_version),
        )
        .where(*conditions)
        .order_by(*(key.column.desc() if key.descending else key.column.asc() for key in order))
        # Read bit by bit. Only the text of the file is in memory as a whole.
        .execution_options(yield_per=200)
    )
    with session.execute(query) as rows:
        cases = (
            {
                "key": key,
                "title": title,
                "preconditions": preconditions,
                "priority": priority,
                "kind": kind,
                "status": status,
                "tags": tags,
                # The text of shared steps too. An import finds out that they are the same.
                "steps": [step.model_dump() for step in all_steps(steps)],
            }
            for key, title, preconditions, priority, kind, status, tags, steps in rows
        )
        text = _as_csv(cases, filters.separator) if filters.format == "csv" else _as_json(cases)
    return f"{project.slug}-test-cases.{filters.format}", text


def _as_csv(cases: Iterable[dict[str, Any]], separator: Separator) -> str:
    """One row for each step. The fields of the case are only in its first row."""
    file = StringIO(newline="")
    file.write("\ufeff")  # Otherwise Excel takes it for another encoding.
    writer = csv.writer(file, delimiter=layouts.SEPARATORS[separator])
    writer.writerow(layouts.TMS_COLUMNS)
    for case in cases:
        fields = [case[name] for name in ("title", "preconditions", "priority", "kind", "status")]
        fields.append(", ".join(case["tags"]))
        for number, step in enumerate(case["steps"] or [None], 1):
            cells = (
                [str(number), step["action"], step["data"], step["expected"]] if step else [""] * 4
            )
            row = [case["key"], *(fields if number == 1 else [""] * len(fields)), *cells]
            writer.writerow([layouts.with_guard(cell) for cell in row])
    return file.getvalue()


def _as_json(cases: Iterable[dict[str, Any]]) -> str:
    data = {"format": JSON_NAME, "version": JSON_VERSION, "cases": list(cases)}
    return json.dumps(data, ensure_ascii=False, indent=1)
