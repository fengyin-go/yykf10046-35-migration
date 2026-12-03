"""复核迁移接口：迁移开关、旧引用回填、迁移联核对、补证绑定、从预测发起纠错。

业务判断都在 app/services 里，路由只做参数传递与回执包装。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import ActionResult, EntryPayload
from app.services import service_for
from app.services.feedback import FeedbackService
from app.services.history import record_audit
from app.services.migration import migration_service
from app.services.review import ReviewService
from pydantic import BaseModel

router = APIRouter(prefix="/api", tags=["复核迁移"])


def review_service() -> ReviewService:
    service = service_for("review")
    assert isinstance(service, ReviewService)
    return service


def feedback_service() -> FeedbackService:
    service = service_for("feedback")
    assert isinstance(service, FeedbackService)
    return service


class SwitchPayload(BaseModel):
    enabled: bool


class BindPayload(BaseModel):
    预测身份: str = ""
    证据: str = ""
    经办人: str = ""


@router.get("/migration/status")
def migration_status() -> dict:
    """迁移看板：开关状态与旧引用补证进度。"""
    return migration_service.status()


@router.post("/migration/switch", response_model=ActionResult)
def migration_switch(payload: SwitchPayload) -> ActionResult:
    """升版/回滚切换：只开关新协议入口，已写入的预测身份保留可追查。"""
    enabled = migration_service.set_enabled(payload.enabled)
    record_audit("迁移开关切换", "系统", f"review_migration={'on' if enabled else 'off'}")
    return ActionResult(
        ok=True,
        message=f"复核迁移已{'升版' if enabled else '回滚'}",
        entry=migration_service.status(),
    )


@router.post("/migration/backfill", response_model=ActionResult)
def migration_backfill() -> ActionResult:
    """旧引用回填：给存量复核单补登绑定状态，幂等。"""
    stamped = migration_service.backfill()
    record_audit("旧引用回填", "系统", f"补记待补证 {stamped} 条")
    return ActionResult(ok=True, message=f"旧引用回填完成，补记 {stamped} 条待补证")


@router.get("/review/{entry_id}/migration-link")
def review_migration_link(entry_id: int) -> dict:
    """旧复核引用迁移联：原编号、复核意见、候选回执与核对结果。"""
    link, message = review_service().migration_link(entry_id)
    if link is None:
        raise HTTPException(status_code=404, detail=message)
    return link


@router.post("/review/{entry_id}/bind", response_model=ActionResult)
def review_bind(entry_id: int, payload: BindPayload) -> ActionResult:
    """补证绑定：证据足够时把旧引用关联到具体模型预测。"""
    entry, message = review_service().bind(
        entry_id, payload.预测身份, payload.证据, payload.经办人
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/prediction/{entry_id}/feedback", response_model=ActionResult)
def prediction_feedback(entry_id: int, payload: EntryPayload) -> ActionResult:
    """从预测发起纠错：仅升版后且该预测有已生效绑定复核时允许。"""
    entry, message = feedback_service().initiate_from_prediction(entry_id, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)
