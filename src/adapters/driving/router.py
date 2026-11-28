import uuid
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from fastapi.responses import HTMLResponse

from src.adapters.driven.sqlite_artifact_repository import SqliteArtifactRepository
from src.adapters.driven.sqlite_page_repository import SqlitePageRepository
from src.adapters.driving.schemas import (
    BuildResponse,
    IntegrityResponse,
    PageCreationPayload,
    PageListResponse,
    PageResponse,
)
from src.adapters.driving.security import require_internal_key
from src.core.entities import Page, PageStatus
from src.core.errors import (
    ArtifactNotFoundError,
    DomainException,
    PageConflictError,
    PageNotFoundError,
)
from src.slices.compile_artifact.ports import CompileArtifactPort
from src.slices.generate_sources.ports import GenerateSourcesPort
from src.slices.manage_artifacts.ports import ManageArtifactsPort

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_internal_key)])

# Dependencies injection container references (initialized in main.py)
_page_repo: Optional[SqlitePageRepository] = None
_artifact_repo: Optional[SqliteArtifactRepository] = None
_generate_service: Optional[GenerateSourcesPort] = None
_compile_service: Optional[CompileArtifactPort] = None
_manage_service: Optional[ManageArtifactsPort] = None


def set_dependencies(
    page_repo: SqlitePageRepository,
    artifact_repo: SqliteArtifactRepository,
    generate_service: GenerateSourcesPort,
    compile_service: CompileArtifactPort,
    manage_service: ManageArtifactsPort,
):
    global _page_repo, _artifact_repo, _generate_service, _compile_service, _manage_service
    _page_repo = page_repo
    _artifact_repo = artifact_repo
    _generate_service = generate_service
    _compile_service = compile_service
    _manage_service = manage_service


def _to_page_response(
    page: Page,
    checksum_sha256: Optional[str] = None,
    engine: Optional[str] = None,
) -> PageResponse:
    if checksum_sha256 is None and _artifact_repo is not None:
        artifact = _artifact_repo.get_by_page_id(page.page_id)
        checksum_sha256 = artifact.checksum_sha256 if artifact else None
    if engine is None and page.build_id and _page_repo is not None:
        build = _page_repo.get_build(page.build_id)
        engine = build.engine.value if build else None
    return PageResponse(
        page_id=page.page_id,
        document_id=page.document_id,
        slug=page.slug,
        content_type=page.content_type,
        status=page.status.value,
        build_id=page.build_id,
        output_url=page.output_url,
        checksum_sha256=checksum_sha256,
        engine=engine,
        created_at=page.created_at,
    )


def _run_pipeline(page_id: str, snapshot: dict, build_id: str):
    bundle = _generate_service.execute(snapshot)
    _compile_service.execute(bundle, build_id)
    page = _page_repo.get_page(page_id)
    if page:
        page.build_id = build_id
        page.output_url = f"/api/v1/pages/{page_id}/content"
        page.status = PageStatus.COMPLETED
        _page_repo.save_page(page)


@router.post("/pages", response_model=PageResponse)
def create_page(
    payload: PageCreationPayload,
    background_tasks: BackgroundTasks,
    response: Response,
):
    existing_page = _page_repo.get_by_slug(payload.slug)
    if existing_page:
        if existing_page.document_id != payload.document_id:
            raise HTTPException(
                status_code=409,
                detail=f"Slug '{payload.slug}' already belongs to another document.",
            )
        page_id = existing_page.page_id
    else:
        page_id = payload.page_id or f"page-{uuid.uuid4().hex[:12]}"

    build_id = f"bld-{uuid.uuid4().hex[:12]}"
    snapshot_dict = payload.model_dump()
    snapshot_dict["page_id"] = page_id

    page = Page(
        page_id=page_id,
        document_id=payload.document_id,
        slug=payload.slug,
        content_type=payload.content_type,
        status=PageStatus.GENERATING,
        build_id=build_id,
        output_url=f"/api/v1/pages/{page_id}/content",
        source_snapshot=snapshot_dict,
    )
    _page_repo.save_page(page)

    if payload.async_mode:
        background_tasks.add_task(_run_pipeline, page_id, snapshot_dict, build_id)
        response.status_code = status.HTTP_202_ACCEPTED
        return _to_page_response(page)

    try:
        bundle = _generate_service.execute(snapshot_dict)
        artifact, _build_job = _compile_service.execute(bundle, build_id)
        page.status = PageStatus.COMPLETED
        _page_repo.save_page(page)

        response.status_code = status.HTTP_201_CREATED
        return _to_page_response(
            page, checksum_sha256=artifact.checksum_sha256, engine=bundle.engine.value
        )
    except DomainException as e:
        page.status = PageStatus.FAILED
        _page_repo.save_page(page)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        page.status = PageStatus.FAILED
        _page_repo.save_page(page)
        raise HTTPException(status_code=500, detail=f"Pipeline error: {str(e)}")


@router.get("/pages", response_model=PageListResponse)
def list_pages(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    content_type: Optional[str] = Query(default=None),
    cursor: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
):
    items, next_cursor = _manage_service.list_pages(
        status=status_filter,
        content_type=content_type,
        cursor=cursor,
        limit=limit,
    )
    return PageListResponse(
        items=[_to_page_response(page) for page in items],
        next_cursor=next_cursor,
    )


@router.get("/pages/{page_id}", response_model=PageResponse)
def get_page(page_id: str):
    page = _page_repo.get_page(page_id)
    if not page:
        raise HTTPException(status_code=404, detail=f"Page '{page_id}' not found.")
    return _to_page_response(page)


@router.delete("/pages/{page_id}", status_code=204)
def delete_page(page_id: str):
    try:
        _manage_service.delete_page(page_id)
        return Response(status_code=204)
    except PageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Page '{page_id}' not found.")
    except PageConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/pages/{page_id}/publish", response_model=PageResponse)
def publish_page(page_id: str):
    try:
        page = _manage_service.publish_page(page_id)
        return _to_page_response(page)
    except PageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Page '{page_id}' not found.")
    except PageConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/pages/{page_id}/archive", response_model=PageResponse)
def archive_page(page_id: str):
    try:
        page = _manage_service.archive_page(page_id)
        return _to_page_response(page)
    except PageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Page '{page_id}' not found.")
    except PageConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/pages/{page_id}/content", response_class=HTMLResponse)
def get_page_content(page_id: str):
    try:
        content_bytes, mime_type = _manage_service.get_content(page_id)
        return Response(content=content_bytes, media_type=mime_type)
    except PageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Page '{page_id}' not found.")
    except ArtifactNotFoundError:
        raise HTTPException(
            status_code=404, detail=f"Artifact for page '{page_id}' not found."
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to serve artifact: {str(e)}")


@router.get("/pages/{page_id}/verify", response_model=IntegrityResponse)
def verify_page_integrity(page_id: str, auto_repair: bool = True):
    try:
        result = _manage_service.verify_integrity(page_id, auto_repair=auto_repair)
        return IntegrityResponse(**result)
    except PageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Page '{page_id}' not found.")
    except ArtifactNotFoundError:
        raise HTTPException(
            status_code=404, detail=f"Artifact for page '{page_id}' not found."
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Integrity check failed: {str(e)}")


@router.post("/pages/{page_id}/rebuild", response_model=PageResponse)
def rebuild_page(page_id: str):
    try:
        artifact = _manage_service.rebuild(page_id)
        page = _page_repo.get_page(page_id)
        return _to_page_response(page, checksum_sha256=artifact.checksum_sha256)
    except PageNotFoundError:
        raise HTTPException(status_code=404, detail=f"Page '{page_id}' not found.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Rebuild failed: {str(e)}")


@router.get("/builds/{build_id}", response_model=BuildResponse)
def get_build(build_id: str):
    build = _page_repo.get_build(build_id)
    if not build:
        raise HTTPException(status_code=404, detail=f"Build '{build_id}' not found.")
    return BuildResponse(
        build_id=build.build_id,
        page_id=build.page_id,
        engine=build.engine.value,
        status=build.status.value,
        error_message=build.error_message,
        started_at=build.started_at,
        completed_at=build.completed_at,
    )
