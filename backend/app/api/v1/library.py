from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select

from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.models.library import Folder, Tag
from app.repositories import library as repo
from app.schemas.library import (
    Batch,
    Edit,
    Favorite,
    Group,
    GroupName,
    Listing,
    Overview,
    QueryParams,
    Record,
)
from app.schemas.system import Result
from app.services import library as service
from app.services import pdf_store

router = APIRouter(tags=["个人文献库"])


@router.post(
    "/papers/upload",
    summary="导入一篇 PDF 并提取嵌入题录",
    status_code=201,
    responses={409: {"description": "已存在，返回本人库中的文献编号和所在位置"}},
)
async def upload(
    request: Request, db: DB, user: Me, file: UploadFile
) -> Result[Record]:
    try:
        row = await pdf_store.save(db, user.id, file)
    except pdf_store.Duplicate as exc:
        result = Result(
            code=31002 if exc.trash else 31001,
            message="同一文件已在回收站" if exc.trash else "同一文件已在文献库",
            data={"id": exc.paper_id, "trash": exc.trash},
            request_id=request.state.request_id,
        )
        return JSONResponse(result.model_dump(), status_code=409)
    return ok(request, Record.model_validate(row))


@router.get("/papers", summary="按题名、作者、DOI 或文件名检索并分页")
async def papers(
    request: Request, db: DB, user: Me, filters: Annotated[QueryParams, Query()]
) -> Result[Listing]:
    return ok(request, await repo.listing(db, user.id, filters))


@router.get("/papers/overview", summary="查看个人文献统计、最近五篇导入和文件上限")
async def overview(request: Request, db: DB, user: Me) -> Result[Overview]:
    return ok(request, await repo.overview(db, user.id))


@router.post("/papers/batch", summary="批量移动、添加标签、回收或恢复，整批提交")
async def batch(request: Request, db: DB, user: Me, data: Batch) -> Result[int]:
    return ok(request, await service.batch(db, user.id, data))


@router.get("/papers/{key}", summary="查询本人文献详情")
async def detail(request: Request, db: DB, user: Me, key: int) -> Result[Record]:
    row = await repo.owned(db, user.id, key)
    return ok(request, (await repo.records(db, user.id, [row]))[0])


@router.get(
    "/papers/{key}/download",
    summary="下载本人上传的 PDF 原件",
    response_class=FileResponse,
)
async def download(db: DB, user: Me, key: int) -> FileResponse:
    row = await repo.owned(db, user.id, key)
    path = pdf_store.paper_path(user.id, row.storage_key)
    if not path.is_file():
        raise HTTPException(404, "原文件缺失，请联系管理员检查存储")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=row.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.patch("/papers/{key}", summary="更新题录、文件夹和标签")
async def edit(
    request: Request, db: DB, user: Me, key: int, data: Edit
) -> Result[Record]:
    return ok(request, await service.edit(db, user.id, key, data))


@router.put("/papers/{key}/favorite", summary="明确设置收藏状态")
async def favorite(
    request: Request, db: DB, user: Me, key: int, data: Favorite
) -> Result[Record]:
    return ok(request, await service.edit(db, user.id, key, data))


@router.delete("/papers/{key}", summary="移入个人回收站")
async def trash(request: Request, db: DB, user: Me, key: int) -> Result[int]:
    return ok(
        request, await service.batch(db, user.id, Batch(ids=[key], action="trash"))
    )


@router.post("/papers/{key}/restore", summary="从回收站恢复文献")
async def restore(request: Request, db: DB, user: Me, key: int) -> Result[int]:
    return ok(
        request, await service.batch(db, user.id, Batch(ids=[key], action="restore"))
    )


def group_routes(path: str, model: type[Folder] | type[Tag], label: str) -> None:
    """两种个人分组复用同样的接口，模型只由服务端注册决定。"""

    @router.get(path, summary="列出个人" + label)
    async def groups(request: Request, db: DB, user: Me) -> Result[list[Group]]:
        rows = await db.scalars(
            select(model).where(model.user_id == user.id).order_by(model.name)
        )
        return ok(request, [Group.model_validate(row) for row in rows])

    @router.post(path, summary="创建" + label, status_code=201)
    async def create(
        request: Request, db: DB, user: Me, data: GroupName
    ) -> Result[Group]:
        return ok(request, await service.name_group(db, user.id, model, data.name))

    @router.patch(path + "/{key}", summary="重命名" + label)
    async def rename(
        request: Request, db: DB, user: Me, key: int, data: GroupName
    ) -> Result[Group]:
        return ok(request, await service.name_group(db, user.id, model, data.name, key))

    @router.delete(path + "/{key}", summary="删除" + label + "并保留全部文献")
    async def remove(request: Request, db: DB, user: Me, key: int) -> Result[None]:
        await service.remove_group(db, user.id, model, key)
        return ok(request, None)


group_routes("/folders", Folder, "文件夹")
group_routes("/tags", Tag, "标签")
