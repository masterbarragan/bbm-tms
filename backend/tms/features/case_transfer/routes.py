"""The name of this package comes before `cases`, so its routes do too. After them,
`/{key}` would take "export" for the key of a case."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response
from fastapi.security.utils import get_authorization_scheme_param
from starlette.datastructures import Headers

from tms.access import Role, TokenPrincipal, open_project
from tms.api import PrincipalDep, SessionDep, SettingsDep, find_principal
from tms.core.config import Settings
from tms.core.db import Database
from tms.features.case_transfer import service
from tms.features.case_transfer.schemas import (
    ExportFilters,
    ImportFile,
    ImportRequest,
    ImportResult,
    Preview,
)

router = APIRouter(prefix="/projects/{project_id}/test-cases", tags=["import and export"])

CONTENT_TYPES = {"csv": "text/csv; charset=utf-8", "json": "application/json"}


def who_may_import(database: Database, settings: Settings) -> Callable[[Headers, str], str]:
    """For `BodyLimitMiddleware`: the same checks as the routes make, before it reads a file."""

    def check(headers: Headers, project_id: str) -> str:
        scheme, token = get_authorization_scheme_param(headers.get("authorization"))
        with database.transaction() as session:
            principal = find_principal(
                session, settings, token if scheme.lower() == "bearer" else ""
            )
            open_project(session, principal, int(project_id), Role.QA_LEAD)
            if isinstance(principal, TokenPrincipal):  # Two projects can have one of this name.
                return f"token:{principal.token_id}"
            return principal.actor_ref

    return check


@router.post("/import/preview")
def preview_import(
    project_id: int,
    body: ImportFile,
    session: SessionDep,
    principal: PrincipalDep,
    settings: SettingsDep,
) -> Preview:
    """What importing the file would do. Without a `mapping`, one is suggested."""
    return service.preview(session, principal, project_id, body, settings.max_import_bytes)


@router.post("/import")
def import_cases(
    project_id: int,
    body: ImportRequest,
    session: SessionDep,
    principal: PrincipalDep,
    settings: SettingsDep,
    # Not declared as required: an outsider would get another answer than 404 without it.
    idempotency_key: Annotated[
        str | None,
        Header(description="Required. The same request with the same key imports only once."),
    ] = None,
) -> ImportResult:
    """Import what the preview with this `preview_hash` said, or nothing."""
    return service.import_cases(
        session, principal, project_id, body, idempotency_key, settings.max_import_bytes
    )


@router.get("/export", response_class=Response)
def export_cases(
    project_id: int,
    filters: Annotated[ExportFilters, Query()],
    session: SessionDep,
    principal: PrincipalDep,
) -> Response:
    """All cases that fit the filters, as a file."""
    name, text = service.export_cases(session, principal, project_id, filters)
    return Response(
        text.encode(),
        media_type=CONTENT_TYPES[filters.format],
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
