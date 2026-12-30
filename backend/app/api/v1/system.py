from fastapi import APIRouter, HTTPException, Request

from app.core.config import settings
from app.schemas.system import Health, Result, SystemInfo
from app.services.health import check_database

router = APIRouter(tags=["系统"])


@router.get("/health", summary="服务健康检查")
async def health(request: Request) -> Result[Health]:
    return Result(data=Health(), request_id=request.state.request_id)


@router.get(
    "/health/db", summary="数据库连接检查", responses={503: {"model": Result[None]}}
)
async def database(request: Request) -> Result[Health]:
    try:
        await check_database()
    except Exception:  # noqa: BLE001  统一屏蔽不同驱动的连接异常
        # 驱动异常可能携带账号和主机名，将详细错误隔离在服务内部。
        raise HTTPException(503, "数据库未配置或连接失败") from None
    return Result(data=Health(), request_id=request.state.request_id)


@router.get("/system/info", summary="公开系统信息")
async def info(request: Request) -> Result[SystemInfo]:
    return Result(
        data=SystemInfo(
            name=settings.app_name,
            version=request.app.version,
            environment=settings.environment,
        ),
        request_id=request.state.request_id,
    )
