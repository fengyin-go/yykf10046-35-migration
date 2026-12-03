"""迁移事件留痕：关键迁移动作写进审计追踪模块，切换与回滚后仍可追查。

留痕失败不阻断主流程；调用方须在 store.edit 事务之外调用，避免嵌套写锁。
"""
from __future__ import annotations

from datetime import date

from app.store import store


def record_audit(action: str, operator: str, scope: str) -> None:
    try:
        with store.edit("audit"):
            rows = store.rows("audit")
            new_id = max((int(row.get("id", 0)) for row in rows), default=0) + 1
            rows.append({
                "id": new_id,
                "status": "已确认",
                "pending": False,
                "abnormal": False,
                "操作时间": date.today().isoformat(),
                "操作类型": action,
                "操作人员": operator or "系统",
                "影响范围": scope,
                "登记编号": f"AUDI-{new_id:04d}",
                "负责人": operator or "系统",
                "附注": "复核迁移留痕",
            })
    except Exception:
        pass
