"""营养盐监测领域服务。

关键口径：
- 数值 0 与能解析为 0 的历史文本（"0"、"0.0"、"0 mg/L" 等）都是实测零浓度，
  登记后必须进入样品数和合计的统计分母，不能按缺测扣除。
- 空白、"未测" 等缺测标记、无法解析的无效数字各自保留独立拒收原因，不进统计。
- 同一站点/采样深度/监测时间的重报只允许一条代表样品进入统计分母。
- 登记时若监测周期存在在编或送审中的评价报告，样品（含零浓度）自动关联该报告，
  送审后补录的标记为后补样，回执说明去向。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService, is_blank
from app.store import store

CONCENTRATION_FIELDS = ["硝酸盐浓度", "磷酸盐浓度", "硅酸盐浓度", "氨氮浓度"]
UNMEASURED_TOKENS = {"未测", "未检测", "无数据", "—", "-"}
REJECTION_MODULE = "nutrient_rejection"


def parse_concentration(raw: Any) -> tuple[float | None, str | None]:
    """把填报值解析为实测浓度。

    返回 (解析值, 拒收原因)；解析成功时拒收原因为 None。
    0 与文本零返回 (0.0, None)，是合法实测值。
    """
    if is_blank(raw):
        return None, "空白未填报"
    if isinstance(raw, bool):
        return None, f"无效数字「{raw}」"
    if isinstance(raw, (int, float)):
        value = float(raw)
        if value < 0:
            return None, f"不能为负数「{raw}」"
        return value, None
    text = str(raw).strip()
    if text in UNMEASURED_TOKENS:
        return None, f"「{text}」属于未测，不是实测数据"
    numeric_text = text.replace("mg/L", "").replace("mg/l", "").replace("毫克/升", "").strip()
    try:
        value = float(numeric_text)
    except ValueError:
        return None, f"无效数字「{text}」"
    if value < 0:
        return None, f"不能为负数「{text}」"
    return value, None


def cycle_of(monitor_time: Any) -> str:
    """监测时间归并到监测周期（YYYY-MM）；无法识别时按原文归类。"""
    text = "" if monitor_time is None else str(monitor_time).strip()
    if len(text) >= 7 and text[4] == "-":
        return text[:7]
    return text or "未注明周期"


def sample_key_of(values: dict[str, Any]) -> str:
    return "|".join(
        str(values.get(field, "") or "").strip()
        for field in ("监测站点", "监测时间", "采样深度")
    )


class NutrientMonitorService(BaseModuleService):
    MODULE = "nutrient_monitor"
    ENTITY = "营养盐数据"
    OPERATION_TERM = "采集水样"
    ACTION_HOLD = None
    LIST_FIELDS = ["监测站点", "硝酸盐浓度", "磷酸盐浓度", "硅酸盐浓度", "氨氮浓度", "采样深度", "监测时间", "备注说明"]
    REQUIRED_FIELDS = ["监测站点", "硝酸盐浓度", "磷酸盐浓度"]
    STATUS_ORDER = ["待采集", "已采集", "已分析", "超标预警"]
    ACTION_RULES = {"采集水样": "已采集", "提交数据": "已分析", "标记预警": "超标预警"}
    NEGATIVE_ACTIONS = []

    # ------------------------------------------------------------------ 登记
    def validate_values(self, values: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        for field in self.REQUIRED_FIELDS:
            if is_blank(values.get(field)):
                errors.append(f"缺少必填字段：{field}（空白不能作为实测登记）")
        for field in CONCENTRATION_FIELDS:
            if is_blank(values.get(field)):
                continue
            _, reason = parse_concentration(values.get(field))
            if reason is not None:
                errors.append(f"{field}{reason}，已拒收且不计入统计")
        return errors

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE):
            entry, errors = self._create_entry(values)
            if errors:
                self._record_rejection(values, errors)
            return entry, errors

    def finalize_entry(
        self,
        entry: dict[str, Any],
        values: dict[str, Any],
        rows: list[dict[str, Any]],
    ) -> None:
        # 保留原始填报文本，同时写入解析后的数值，统计只认解析值（含 0.0）。
        for field in CONCENTRATION_FIELDS:
            raw = values.get(field)
            entry[field] = raw
            if not is_blank(raw):
                parsed, reason = parse_concentration(raw)
                if reason is None:
                    entry[f"{field}_实测值"] = parsed
                    entry[f"{field}_零浓度"] = parsed == 0
        entry["样品标识"] = sample_key_of(values)
        entry["监测周期"] = cycle_of(values.get("监测时间"))

        duplicate_of = next(
            (row["id"] for row in rows if row.get("样品标识") == entry["样品标识"]),
            None,
        )
        entry["重报标记"] = duplicate_of is not None
        entry["重报来源"] = duplicate_of
        entry["统计有效"] = duplicate_of is None

        self._link_report(entry)

    def _link_report(self, entry: dict[str, Any]) -> None:
        """把样品关联到同周期在编/送审/已审定的评价报告，送审后补录算后补样。"""
        reports = store.rows("assessment_report")
        candidates = [
            row for row in reports
            if str(row.get("监测周期", "")).strip() == entry["监测周期"]
            and row.get("status") != "已发布"
        ]
        if not candidates:
            entry["关联报告"] = None
            entry["补报性质"] = "常规样"
            return
        report = max(candidates, key=lambda row: int(row.get("id", 0)))
        entry["关联报告"] = {
            "报告编号": report["id"],
            "报告标题": report.get("报告标题", ""),
            "监测周期": report.get("监测周期", ""),
            "报告状态": report.get("status", ""),
        }
        entry["补报性质"] = "后补样" if report.get("status") in ("已提交", "已审定") else "常规样"

    def _record_rejection(self, values: dict[str, Any], errors: list[str]) -> None:
        log_rows = store.rows(REJECTION_MODULE)
        log_rows.append({
            "id": max((int(row.get("id", 0)) for row in log_rows), default=0) + 1,
            "拒收时间": date.today().isoformat(),
            "监测站点": values.get("监测站点"),
            "监测时间": values.get("监测时间"),
            "填报内容": {field: values.get(field) for field in CONCENTRATION_FIELDS},
            "拒收原因": errors,
        })
        store.persist(REJECTION_MODULE, log_rows)

    def receipt_message(self, entry: dict[str, Any]) -> str:
        parts = [f"{self.ENTITY}已登记（编号 {entry['id']}）"]
        zero_fields = [
            field for field in CONCENTRATION_FIELDS
            if entry.get(f"{field}_零浓度")
        ]
        if zero_fields:
            parts.append(
                "、".join(zero_fields)
                + f"为实测零浓度 0 mg/L，已计入监测周期 {entry['监测周期']} 的样品数与合计统计分母"
            )
        linked = entry.get("关联报告")
        if linked:
            relation = "后补样复核" if entry["补报性质"] == "后补样" else "常规纳入"
            parts.append(
                f"已按{relation}关联评价报告《{linked['报告标题']}》（编号 {linked['报告编号']}，状态：{linked['报告状态']}）"
            )
        else:
            parts.append(f"监测周期 {entry['监测周期']} 暂无在编或送审报告，样品未关联报告")
        if entry.get("重报标记"):
            parts.append(
                f"与编号 {entry['重报来源']} 为同一站点/时间/深度的重报，统计分母只计一次"
            )
        return "；".join(parts)

    # ------------------------------------------------------------------ 统计
    def canonical_samples(self, cycle: str | None = None) -> list[dict[str, Any]]:
        """返回每个样品标识的代表记录（同标识取最早登记的一条），零浓度不剔除。"""
        chosen: dict[str, dict[str, Any]] = {}
        for row in store.rows(self.MODULE):
            if cycle is not None and row.get("监测周期") != cycle:
                continue
            key = row.get("样品标识")
            if key not in chosen or int(row["id"]) < int(chosen[key]["id"]):
                chosen[key] = row
        return [chosen[key] for key in sorted(chosen, key=lambda k: int(chosen[k]["id"]))]

    def period_report(self, cycle: str) -> dict[str, Any]:
        rows = [row for row in store.rows(self.MODULE) if row.get("监测周期") == cycle]
        canonical = self.canonical_samples(cycle)
        # 统计分母只认有解析实测值（含 0.0）的代表样品；无法解析的历史行不进分母。
        samples = [row for row in canonical if row.get("硝酸盐浓度_实测值") is not None]
        duplicates = [row for row in rows if row.get("重报标记")]
        nitrate_values = [float(row["硝酸盐浓度_实测值"]) for row in samples]
        nitrate_total = round(sum(nitrate_values), 6)
        sample_count = len(samples)
        zero_count = sum(1 for value in nitrate_values if value == 0)
        late = [row for row in samples if row.get("补报性质") == "后补样"]
        linked_reports = sorted(
            {
                row["关联报告"]["报告编号"]
                for row in samples
                if row.get("关联报告")
            }
        )
        return {
            "监测周期": cycle,
            "样品数": sample_count,
            "硝酸盐合计": nitrate_total,
            "硝酸盐平均": round(nitrate_total / sample_count, 6) if sample_count else None,
            "零浓度样品数": zero_count,
            "后补样品数": len(late),
            "重报剔除条数": len(duplicates),
            "关联报告编号": linked_reports,
            "样品明细": [self._sample_brief(row) for row in samples],
            "重报明细": [self._sample_brief(row) for row in duplicates],
        }

    @staticmethod
    def _sample_brief(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "编号": row["id"],
            "监测站点": row.get("监测站点"),
            "监测时间": row.get("监测时间"),
            "采样深度": row.get("采样深度"),
            "硝酸盐原始值": row.get("硝酸盐浓度"),
            "硝酸盐实测值": row.get("硝酸盐浓度_实测值"),
            "零浓度": bool(row.get("硝酸盐浓度_零浓度")),
            "补报性质": row.get("补报性质"),
            "重报标记": bool(row.get("重报标记")),
            "统计有效": bool(row.get("统计有效", True)),
            "关联报告": row.get("关联报告"),
            "复核状态": row.get("复核状态", "待复核" if row.get("补报性质") == "后补样" else "无需复核"),
        }

    def rejections(self) -> list[dict[str, Any]]:
        return list(store.rows(REJECTION_MODULE))
