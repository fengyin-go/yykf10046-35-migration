"""人工复核领域服务：复核确认后最终类别回写关联预测，纠错触发标注更新。

迁移约定：
- 存量复核单的「预测编号」保存的是案例编号（旧引用）；新单可登记「预测身份」，
  即预测记录的登记编号，把复核直接关联到具体预测。
- 旧引用通过迁移联核对候选回执：唯一候选为有效绑定，同案多预测为补证待办；
  只有证据足够（多候选必须填写迁移证据）才能把旧引用绑定到具体模型预测。
- 确认复核按实际核对到的预测身份回写人工类别；未补证的旧单不能改写任何
  新版预测。该核对不依赖迁移开关，回填中与回滚后同样生效。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, DomainError
from app.services.history import record_audit
from app.services.migration import migration_service
from app.store import store


class ReviewService(BaseModuleService):
    MODULE = "review"
    ENTITY = "人工复核"
    OPERATION_TERM = "确认复核"
    LIST_FIELDS = ["预测编号", "复核人员", "复核意见", "预测身份", "最终类别",
                   "绑定状态", "迁移证据", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["预测编号", "复核人员", "复核意见"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认复核": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    # ---- 预测查找 ----
    def find_prediction(self, pred_id: str) -> dict[str, Any] | None:
        """按案例编号查找关联预测记录（旧引用兼容）。"""
        for row in store.rows("prediction"):
            if str(row.get("案例编号", "")) == pred_id:
                return row
        return None

    def find_prediction_by_identity(self, identity: str) -> dict[str, Any] | None:
        """按预测登记身份（登记编号）查找具体预测。"""
        for row in store.rows("prediction"):
            if str(row.get("登记编号", "")) == identity:
                return row
        return None

    def candidates_for(self, case_no: str) -> list[dict[str, Any]]:
        """同一案例编号下的全部预测回执（可能含多个模型版本）。"""
        return [
            row for row in store.rows("prediction")
            if str(row.get("案例编号", "")) == case_no
        ]

    # ---- 登记 ----
    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        values = dict(values)
        identity = str(values.get("预测身份") or "").strip()
        if identity:
            if not migration_service.enabled():
                raise DomainError("迁移开关已回滚，暂不能登记预测身份，请按案例编号登记旧单")
            pred = self.find_prediction_by_identity(identity)
            if pred is None:
                raise DomainError(f"预测身份 {identity} 没有对应的预测记录")
            case_no = str(values.get("预测编号") or "").strip()
            pred_case = str(pred.get("案例编号", ""))
            if case_no and case_no != pred_case:
                raise DomainError(
                    f"预测身份 {identity} 属于案例 {pred_case}，与所填案例编号不符"
                )
            values["预测编号"] = pred_case
            values["绑定状态"] = "已绑定"
            values["迁移证据"] = (
                str(values.get("迁移证据") or "").strip() or "新协议登记预测身份"
            )
        else:
            values["预测身份"] = ""
            values["绑定状态"] = "待补证"
            values["迁移证据"] = ""
        return super()._create_entry(values)

    # ---- 迁移联 ----
    def migration_link(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """旧复核引用迁移联：原编号、复核意见、候选回执与核对结果一并返回。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        case_no = str(entry.get("预测编号", ""))
        identity = str(entry.get("预测身份") or "").strip()
        candidates = [self._prediction_brief(row) for row in self.candidates_for(case_no)]
        bound = self.find_prediction_by_identity(identity) if identity else None
        if identity:
            verdict = "有效绑定"
        elif len(candidates) == 1:
            verdict = "有效绑定"
        elif len(candidates) > 1:
            verdict = "补证待办"
        else:
            verdict = "无候选"
        link = {
            "review_id": entry.get("id"),
            "登记编号": entry.get("登记编号"),
            "预测编号": case_no,
            "复核人员": entry.get("复核人员"),
            "复核意见": entry.get("复核意见"),
            "最终类别": entry.get("最终类别"),
            "status": entry.get("status"),
            "绑定状态": entry.get("绑定状态") or ("已绑定" if identity else "待补证"),
            "预测身份": identity,
            "迁移证据": entry.get("迁移证据", ""),
            "核对结果": verdict,
            "candidates": candidates,
            "bound_prediction": self._prediction_brief(bound) if bound else None,
            "migration_enabled": migration_service.enabled(),
        }
        return link, ""

    @staticmethod
    def _prediction_brief(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "登记编号": row.get("登记编号"),
            "案例编号": row.get("案例编号"),
            "模型版本": row.get("模型版本"),
            "预测类别": row.get("预测类别"),
            "置信度": row.get("置信度"),
            "status": row.get("status"),
        }

    # ---- 补证绑定 ----
    def bind(
        self,
        entry_id: int,
        identity: str,
        evidence: str,
        operator: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """把旧引用绑定到具体预测：候选内且证据足够才允许。"""
        if not migration_service.enabled():
            return None, "迁移开关已回滚，补证绑定暂不可用"
        identity = identity.strip()
        evidence = evidence.strip()
        if not identity:
            return None, "缺少预测身份，无法绑定"
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if str(entry.get("预测身份") or "").strip():
                return None, f"复核单已绑定预测身份 {entry['预测身份']}，无需重复补证"
            pred = self.find_prediction_by_identity(identity)
            if pred is None:
                return None, f"预测身份 {identity} 没有对应的预测记录"
            case_no = str(entry.get("预测编号", ""))
            candidates = self.candidates_for(case_no)
            if not any(str(row.get("登记编号", "")) == identity for row in candidates):
                return None, f"预测身份 {identity} 不在案例 {case_no} 的候选回执中"
            if len(candidates) > 1 and not evidence:
                return None, (
                    f"案例 {case_no} 存在 {len(candidates)} 个预测回执，"
                    "须填写迁移证据才能绑定"
                )
            entry["预测身份"] = identity
            entry["绑定状态"] = "已绑定"
            entry["迁移证据"] = evidence or "单候选核对绑定"
        record_audit(
            "复核补证绑定",
            operator or str(entry.get("负责人") or ""),
            f"review#{entry_id}→{identity}",
        )
        return entry, f"{self.ENTITY}已绑定预测身份 {identity}"

    # ---- 确认 ----
    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if self.ACTION_RULES.get(action) == "已确认":
            with store.edit(self.MODULE, "prediction"):
                entry, message = self._run_action(entry_id, action)
            if entry is not None:
                record_audit(
                    "复核确认采用",
                    str(entry.get("负责人") or ""),
                    f"review#{entry_id}→{entry.get('预测身份') or entry.get('预测编号')}"
                    f" 最终类别:{entry.get('最终类别') or '维持模型类别'}",
                )
            return entry, message
        return super().run_action(entry_id, action)

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if target == "已确认":
            pred, message = self._resolve_prediction(entry)
            if pred is None:
                return None, message
            pred["status"] = "已确认"
            pred["pending"] = False
            final_category = str(entry.get("最终类别") or "").strip()
            if final_category:
                pred["预测类别"] = final_category
                pred["类别来源"] = "人工复核"
                pred["复核编号"] = entry.get("登记编号") or f"REVIEW-{entry.get('id')}"
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"

    def _resolve_prediction(self, entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """按迁移联核对预测身份：已绑定直接用；唯一候选自动核对；多候选必须补证。"""
        identity = str(entry.get("预测身份") or "").strip()
        if identity:
            pred = self.find_prediction_by_identity(identity)
            if pred is None:
                return None, f"绑定预测身份 {identity} 没有对应的预测记录"
            return pred, ""
        case_no = str(entry.get("预测编号", ""))
        candidates = self.candidates_for(case_no)
        if not candidates:
            return None, f"未找到预测编号 {entry.get('预测编号')} 的关联预测"
        if len(candidates) > 1:
            return None, (
                f"案例 {case_no} 存在 {len(candidates)} 个预测回执，"
                "旧引用未补证绑定，不能改写任何新版预测"
            )
        pred = candidates[0]
        entry["预测身份"] = str(pred.get("登记编号", ""))
        entry["绑定状态"] = "已绑定"
        entry["迁移证据"] = (
            str(entry.get("迁移证据") or "").strip() or "确认时核对唯一候选"
        )
        return pred, ""
