"""纠错反馈领域服务：确认纠错后自动创建标注样本并触发重训计数器。

迁移约定：升版后可以从预测发起纠错，但仅当该预测存在已生效的绑定复核
（合法旧单）时才允许；未经补证的旧单不能采用结果。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.services.history import record_audit
from app.services.migration import migration_service
from app.store import store


class FeedbackService(BaseModuleService):
    MODULE = "feedback"
    ENTITY = "纠错反馈"
    OPERATION_TERM = "确认纠错"
    LIST_FIELDS = ["预测编号", "错误说明", "正确类别", "纠正日期", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["预测编号", "错误说明", "正确类别"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认纠错": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if self.ACTION_RULES.get(action) == "已确认":
            # 确认纠错要同事务写入标注样本，避免跨模块写丢失。
            with store.edit(self.MODULE, "annotation"):
                return self._run_action(entry_id, action)
        return super().run_action(entry_id, action)

    def initiate_from_prediction(
        self, prediction_id: int, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """从预测发起纠错：仅升版后、且该预测有已生效的绑定复核才允许。"""
        if not migration_service.enabled():
            return None, "迁移开关已回滚，暂不能从预测发起纠错"
        pred = store.find("prediction", prediction_id)
        if pred is None:
            return None, f"预测结果 {prediction_id} 不存在或已归档"
        identity = str(pred.get("登记编号", ""))
        bound_reviews = [
            row for row in store.rows("review")
            if str(row.get("预测身份") or "").strip() == identity
            and row.get("status") == "已确认"
        ]
        if not bound_reviews:
            return None, (
                f"预测 {identity} 没有已生效的绑定复核，未经补证的旧单不能采用结果"
            )
        payload = {
            "预测编号": identity,
            "错误说明": str(values.get("错误说明") or "").strip(),
            "正确类别": str(values.get("正确类别") or "").strip(),
            "纠正日期": str(values.get("纠正日期") or "").strip() or date.today().isoformat(),
            "登记编号": str(values.get("登记编号") or "").strip(),
            "负责人": str(values.get("负责人") or "").strip(),
            "附注": str(values.get("附注") or "").strip(),
        }
        with store.edit(self.MODULE):
            entry, missing = self._create_entry(payload)
        if missing:
            return None, f"缺少必填字段：{'、'.join(missing)}"
        record_audit(
            "预测发起纠错",
            payload["负责人"],
            f"prediction#{prediction_id}→feedback#{entry['id']}",
        )
        return entry, f"已从预测 {identity} 发起纠错"

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if target == "已确认":
            # 纠错确认→自动创建标注样本
            annotation_rows = store.rows("annotation")
            new_id = max((int(r.get("id", 0)) for r in annotation_rows), default=0) + 1
            annotation_rows.append({
                "id": new_id,
                "案例编号": entry.get("预测编号", ""),
                "标注类别": entry.get("正确类别", ""),
                "标注人员": "纠错自动标注",
                "标注日期": entry.get("纠正日期", ""),
                "status": "已确认",
                "pending": False, "abnormal": False,
            })
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"
