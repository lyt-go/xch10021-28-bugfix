"""评价报告领域服务。

评价报告引用营养盐浓度时只认实际采样记录：提交审定即冻结监测周期的营养盐统计
快照（样品数、合计、零浓度、缺样项等），之后实验室补报的样品进入「后补样复核」
流程，只追加复核去向，不覆盖已送审的周期结果。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.nutrient_monitor import NutrientMonitorService
from app.store import store


class AssessmentReportService(BaseModuleService):
    MODULE = "assessment_report"
    ENTITY = "报告档案"
    OPERATION_TERM = "提交报告"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告标题", "监测周期", "评价海域", "环境等级", "主要结论", "编制人", "报告状态", "缺样站点", "备注说明"]
    REQUIRED_FIELDS = ["报告标题", "监测周期", "评价海域"]
    STATUS_ORDER = ["编写中", "已提交", "已审定", "已发布"]
    ACTION_RULES = {
        "提交报告": "已提交",
        "审定通过": "已审定",
        "发布报告": "已发布",
        "复核后补样": None,
    }
    NEGATIVE_ACTIONS = []

    def __init__(self) -> None:
        self.nutrient_service = NutrientMonitorService()

    def finalize_entry(
        self,
        entry: dict[str, Any],
        values: dict[str, Any],
        rows: list[dict[str, Any]],
    ) -> None:
        entry.setdefault("缺样站点", values.get("缺样站点", ""))
        entry.setdefault("周期快照", None)
        entry.setdefault("复核记录", [])

    # ------------------------------------------------------------------ 动作
    def _run_action(self, entry_id: int, action: str, remark: str | None = None) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action == "复核后补样":
            return self._review_late_samples(entry, remark)

        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "提交报告":
            entry["周期快照"] = self._freeze_snapshot(entry)
            self._bind_samples(entry)
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"

    def _freeze_snapshot(self, report: dict[str, Any]) -> dict[str, Any]:
        cycle = str(report.get("监测周期", "")).strip()
        period = self.nutrient_service.period_report(cycle)
        missing = [
            item.strip()
            for item in str(report.get("缺样站点", "") or "").replace("，", ",").split(",")
            if item.strip()
        ]
        return {
            "监测周期": cycle,
            "样品数": period["样品数"],
            "硝酸盐合计": period["硝酸盐合计"],
            "硝酸盐平均": period["硝酸盐平均"],
            "零浓度样品数": period["零浓度样品数"],
            "重报剔除条数": period["重报剔除条数"],
            "统计分母说明": f"分母 {period['样品数']} 条实际采样记录，其中零浓度 {period['零浓度样品数']} 条，重报剔除 {period['重报剔除条数']} 条",
            "编制时缺样站点": missing,
            "送审样品编号": [item["编号"] for item in period["样品明细"]],
        }

    def _bind_samples(self, report: dict[str, Any]) -> None:
        cycle = str(report.get("监测周期", "")).strip()
        nutrient_rows = store.rows(self.nutrient_service.MODULE)
        for row in nutrient_rows:
            if row.get("监测周期") != cycle:
                continue
            row["关联报告"] = {
                "报告编号": report["id"],
                "报告标题": report.get("报告标题", ""),
                "监测周期": cycle,
                "报告状态": report["status"],
            }
        store.persist(self.nutrient_service.MODULE, nutrient_rows)

    def _review_late_samples(self, report: dict[str, Any], remark: str | None) -> tuple[dict[str, Any] | None, str]:
        if report.get("status") == "编写中":
            return None, "报告尚未提交审定，不存在后补样复核"
        nutrient_rows = store.rows(self.nutrient_service.MODULE)
        cycle = str(report.get("监测周期", "")).strip()
        pending = [
            row for row in nutrient_rows
            if row.get("监测周期") == cycle
            and row.get("补报性质") == "后补样"
            and row.get("复核状态") != "已复核"
        ]
        if not pending:
            return None, "没有待复核的后补样品"
        reviewed_ids: list[int] = []
        for row in pending:
            row["复核状态"] = "已复核"
            row["复核去向"] = {
                "报告编号": report["id"],
                "报告标题": report.get("报告标题", ""),
                "复核说明": remark or "审查员确认后补实测，已纳入后补样复核台账",
            }
            linked = row.get("关联报告") or {}
            linked.update({
                "报告编号": report["id"],
                "报告标题": report.get("报告标题", ""),
                "监测周期": cycle,
                "报告状态": report.get("status", ""),
            })
            row["关联报告"] = linked
            reviewed_ids.append(int(row["id"]))
        report.setdefault("复核记录", []).append({
            "后补样品编号": reviewed_ids,
            "复核说明": remark or "审查员确认后补实测，冻结快照保持不变",
            "快照是否变更": False,
        })
        store.persist(self.nutrient_service.MODULE, nutrient_rows)
        return report, f"后补样复核完成，编号 {reviewed_ids} 已标记去向；送审快照保持不变"

    # ------------------------------------------------------------------ 详情
    def review_detail(self, entry_id: int) -> dict[str, Any] | None:
        report = store.find(self.MODULE, entry_id)
        if report is None:
            return None
        cycle = str(report.get("监测周期", "")).strip()
        period = self.nutrient_service.period_report(cycle)
        # 只展示有解析实测值（含 0.0）的实际采样记录，与统计分母口径一致。
        linked = [
            self.nutrient_service._sample_brief(row)
            for row in self.nutrient_service.canonical_samples(cycle)
            if row.get("硝酸盐浓度_实测值") is not None
        ]
        late_samples = [item for item in linked if item["补报性质"] == "后补样"]
        return {
            "报告": {key: report.get(key) for key in self.LIST_FIELDS + ["id", "status"]},
            "送审快照": report.get("周期快照"),
            "当前周期统计": period,
            "关联采样记录": linked,
            "后补样复核": late_samples,
            "复核记录": report.get("复核记录", []),
            "差异说明": self._diff_snapshot(report, period),
        }

    @staticmethod
    def _diff_snapshot(report: dict[str, Any], period: dict[str, Any]) -> list[str]:
        snapshot = report.get("周期快照")
        if not snapshot:
            return ["报告尚未提交，暂无冻结快照"]
        notes: list[str] = []
        if snapshot["样品数"] != period["样品数"]:
            notes.append(
                f"送审分母 {snapshot['样品数']} 条，当前周期 {period['样品数']} 条，"
                f"差额来自后补样 {period['后补样品数']} 条；评价结论仍以送审快照为准"
            )
        if snapshot["硝酸盐合计"] != period["硝酸盐合计"]:
            notes.append(
                f"送审硝酸盐合计 {snapshot['硝酸盐合计']}，当前合计 {period['硝酸盐合计']}，差异仅记录在复核台账"
            )
        if not notes:
            notes.append("当前周期统计与送审快照一致，无后补差异")
        return notes
