"""营养盐监测周期报告与评价报告复核接口。

这些固定路径必须在通用资源路由之前注册，避免被 /api/{module} 动态匹配截走。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import ActionPayload, ActionResult
from app.services.assessment_report import AssessmentReportService
from app.services.nutrient_monitor import NutrientMonitorService

router = APIRouter(prefix="/api", tags=["营养盐周期与报告复核"])

nutrient_service = NutrientMonitorService()
report_service = AssessmentReportService()


@router.get("/nutrient_monitor/rejections")
def nutrient_rejections() -> dict:
    """空白、未测、无效数字的拒收台账，各自保留拒收原因。"""
    return {"items": nutrient_service.rejections()}


@router.get("/nutrient_monitor/periods/{cycle}")
def nutrient_period_report(cycle: str) -> dict:
    """监测周期营养盐统计：零浓度计入分母，重报只计一次。"""
    report = nutrient_service.period_report(cycle)
    report["拒收登记"] = [
        item for item in nutrient_service.rejections()
        if str(item.get("监测时间", ""))[:7] == cycle
    ]
    return report


@router.get("/assessment_report/{entry_id}/review")
def assessment_review_detail(entry_id: int) -> dict:
    """评审详情：送审冻结快照、当前周期统计与后补样复核去向并列展示。"""
    detail = report_service.review_detail(entry_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"报告档案 {entry_id} 不存在或已归档")
    return detail


@router.post("/assessment_report/{entry_id}/review")
def assessment_review_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    """审查员对后补样执行复核（如「复核后补样」），不改动已送审快照。"""
    entry, message = report_service.run_action(entry_id, payload.action.strip(), payload.remark)
    return ActionResult(ok=entry is not None, message=message, entry=entry)
