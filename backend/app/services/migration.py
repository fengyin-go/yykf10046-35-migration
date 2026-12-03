"""复核迁移开关与回填：分阶段上线期间提供升版/回滚切换和旧引用补登。

开关语义：
- 升版（on）：允许登记预测身份、补证绑定、从预测发起纠错；
- 回滚（off）：新协议入口关闭，但已写入的预测身份与迁移证据保留可追查，
  迟到的旧协议结果仍按实际核对到的预测身份决定能否改类。
"""
from __future__ import annotations

from typing import Any

from app.store import store

FLAG_KEY = "review_migration"


class MigrationService:
    """迁移开关与旧引用回填，状态持久化在 settings 表。"""

    def enabled(self) -> bool:
        return store.get_setting(FLAG_KEY, "on") != "off"

    def set_enabled(self, enabled: bool) -> bool:
        store.set_setting(FLAG_KEY, "on" if enabled else "off")
        return enabled

    def status(self) -> dict[str, Any]:
        reviews = store.rows("review")

        def has_identity(row: dict[str, Any]) -> bool:
            return bool(str(row.get("预测身份") or "").strip())

        return {
            "review_migration": self.enabled(),
            "复核总数": len(reviews),
            "已绑定预测身份": sum(1 for row in reviews if has_identity(row)),
            "旧引用待补证": sum(
                1 for row in reviews
                if not has_identity(row) and row.get("绑定状态") != "已绑定"
            ),
        }

    def backfill(self) -> int:
        """给尚未标记绑定状态的存量复核单补登状态，幂等，可重复执行。"""
        stamped = 0
        with store.edit("review"):
            for row in store.rows("review"):
                if str(row.get("预测身份") or "").strip():
                    if not str(row.get("绑定状态") or "").strip():
                        row["绑定状态"] = "已绑定"
                    continue
                if not str(row.get("绑定状态") or "").strip():
                    row["绑定状态"] = "待补证"
                    stamped += 1
        return stamped


migration_service = MigrationService()
