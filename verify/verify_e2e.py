"""端到端验收：零浓度登记、周期统计分母、后补样复核与拒收台账。

脚本自带临时库和后端子进程，可重复运行：
    python3 -I /workspace/verify/verify_e2e.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

PORT = 8021
BASE = f"http://127.0.0.1:{PORT}"


def wait_for_health() -> None:
    for _ in range(50):
        try:
            with urllib.request.urlopen(f"{BASE}/api/health", timeout=1) as resp:
                if resp.status == 200:
                    return
        except OSError:
            time.sleep(0.2)
    raise SystemExit("后端测试服务未在预期时间内就绪")


def request_raw(method: str, path: str, payload: dict | None = None) -> tuple[int, str]:
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def request(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    status, raw = request_raw(method, path, payload)
    return status, json.loads(raw)


def main() -> int:
    failures: list[str] = []

    def check(name: str, condition: bool, detail: object = "") -> None:
        print(f"[{'PASS' if condition else 'FAIL'}] {name}" + ("" if condition else f" -> {detail}"))
        if not condition:
            failures.append(name)

    def post(module: str, values: dict) -> dict:
        return request("POST", f"/api/{module}", {"values": values})[1]

    def act(module: str, entry_id: int, action_name: str, remark: str | None = None) -> dict:
        return request("POST", f"/api/{module}/{entry_id}/actions",
                       {"action": action_name, "remark": remark})[1]

    CYCLE = "2026-11"

    # 1) 编制人先建本轮报告，登记 A1 站缺样项
    r = post("assessment_report", {
        "报告标题": "2026年11月监测周期评价报告",
        "监测周期": CYCLE, "评价海域": "A 海区",
        "编制人": "编制人甲", "缺样站点": "A1 站",
    })
    check("报告登记成功", r["ok"], r)
    report_id = r["entry"]["id"]

    # 2) 数值零
    r = post("nutrient_monitor", {
        "监测站点": "A1 站", "硝酸盐浓度": 0, "磷酸盐浓度": 0.2,
        "采样深度": "表层", "监测时间": f"{CYCLE}-03 09:00",
    })
    check("数值 0 不再被判缺必填", r["ok"], r)
    check("回执说明零值去向报告", str(report_id) in r["message"] and "零浓度" in r["message"], r["message"])
    zero_num_id = r["entry"]["id"]
    check("数值零解析为实测 0.0", r["entry"]["硝酸盐浓度_实测值"] == 0.0, r["entry"])
    check("数值零标记零浓度", r["entry"]["硝酸盐浓度_零浓度"] is True)

    # 3) 文本零
    r = post("nutrient_monitor", {
        "监测站点": "A2 站", "硝酸盐浓度": "0 mg/L", "磷酸盐浓度": "0.00",
        "采样深度": "表层", "监测时间": f"{CYCLE}-04 09:00",
    })
    check("文本零登记成功", r["ok"], r)
    check("文本零解析为 0.0", r["entry"]["硝酸盐浓度_实测值"] == 0.0, r["entry"])
    zero_text_id = r["entry"]["id"]

    # 4) 非零样品
    r = post("nutrient_monitor", {
        "监测站点": "A3 站", "硝酸盐浓度": "0.6 mg/L", "磷酸盐浓度": 0.1,
        "采样深度": "表层", "监测时间": f"{CYCLE}-05 09:00",
    })
    check("非零样品登记成功", r["ok"], r)
    normal_id = r["entry"]["id"]

    # 5-7) 拒收：空白 / 未测 / 无效数字 / 负数，各自保留原因
    r = post("nutrient_monitor", {
        "监测站点": "A4 站", "硝酸盐浓度": "   ", "磷酸盐浓度": 0.1,
        "采样深度": "表层", "监测时间": f"{CYCLE}-06 09:00",
    })
    check("空白硝酸盐被拒收", not r["ok"] and "空白" in r["message"], r)

    r = post("nutrient_monitor", {
        "监测站点": "A5 站", "硝酸盐浓度": "未测", "磷酸盐浓度": 0.1,
        "采样深度": "表层", "监测时间": f"{CYCLE}-07 09:00",
    })
    check("未测被拒收并注明原因", not r["ok"] and "未测" in r["message"], r)

    r = post("nutrient_monitor", {
        "监测站点": "A6 站", "硝酸盐浓度": "abc", "磷酸盐浓度": 0.1,
        "采样深度": "表层", "监测时间": f"{CYCLE}-08 09:00",
    })
    check("无效数字被拒收", not r["ok"] and "无效数字" in r["message"], r)

    r = post("nutrient_monitor", {
        "监测站点": "A7 站", "硝酸盐浓度": -1, "磷酸盐浓度": 0.1,
        "采样深度": "表层", "监测时间": f"{CYCLE}-09 09:00",
    })
    check("负数被拒收", not r["ok"] and "负数" in r["message"], r)

    # 8) 重报只计一次
    r = post("nutrient_monitor", {
        "监测站点": "A1 站", "硝酸盐浓度": 0, "磷酸盐浓度": 0.2,
        "采样深度": "表层", "监测时间": f"{CYCLE}-03 09:00",
    })
    check("重报允许登记且标记", r["ok"] and r["entry"]["重报标记"] is True, r)
    check("重报回执提示只计一次", "统计分母只计一次" in r["message"], r["message"])
    dup_id = r["entry"]["id"]

    # 9) 周期报告：零浓度计入分母
    period = request("GET", f"/api/nutrient_monitor/periods/{CYCLE}")[1]
    check("样品数=3（零+零+非零，重报剔除）", period["样品数"] == 3, period)
    check("零浓度样品数=2", period["零浓度样品数"] == 2, period)
    check("硝酸盐合计=0.6（零参与求和）", period["硝酸盐合计"] == 0.6, period)
    check("硝酸盐平均=0.2", period["硝酸盐平均"] == 0.2, period)
    check("重报剔除条数=1", period["重报剔除条数"] == 1, period)
    check("零样品在入统明细",
          {s["编号"] for s in period["样品明细"]} >= {zero_num_id, zero_text_id, normal_id})
    check("重报明细含重报编号", any(s["编号"] == dup_id for s in period["重报明细"]))
    reasons = " ".join(" ".join(x["拒收原因"]) for x in period["拒收登记"])
    check("拒收台账原因各自保留",
          len(period["拒收登记"]) == 4 and all(k in reasons for k in ("空白", "未测", "无效数字")), reasons)

    # 台账列表不丢零浓度样品、不含拒收记录
    lst = request("GET", "/api/nutrient_monitor?size=200")[1]
    ids = {row["id"] for row in lst["items"]}
    check("台账列表包含数值零样品", zero_num_id in ids)
    check("台账列表包含文本零样品", zero_text_id in ids)
    check("台账列表不含拒收记录",
          all(row["监测站点"] not in ("A4 站", "A5 站", "A6 站", "A7 站") for row in lst["items"]))

    # 10) 提交报告：冻结快照，样品关联实际采样记录
    r = act("assessment_report", report_id, "提交报告")
    check("报告提交成功", r["ok"], r)
    snapshot = r["entry"]["周期快照"]
    check("快照分母=3", snapshot["样品数"] == 3, snapshot)
    check("快照零浓度=2", snapshot["零浓度样品数"] == 2)
    check("快照合计=0.6", snapshot["硝酸盐合计"] == 0.6)
    check("快照保留缺样 A1", any("A1" in s for s in snapshot["编制时缺样站点"]), snapshot)
    check("快照分母说明含零浓度条数", "零浓度 2 条" in snapshot["统计分母说明"], snapshot["统计分母说明"])

    # 11) 送审后实验室补报 A1 零浓度 → 后补样
    r = post("nutrient_monitor", {
        "监测站点": "A1 站", "硝酸盐浓度": "0 mg/L", "磷酸盐浓度": 0.2,
        "采样深度": "10米层", "监测时间": f"{CYCLE}-10 14:00",
    })
    check("后补零样登记成功", r["ok"], r)
    check("后补样性质正确", r["entry"]["补报性质"] == "后补样", r["entry"])
    check("后补回执关联已送审报告", r["entry"]["关联报告"]["报告编号"] == report_id, r["entry"])
    late_id = r["entry"]["id"]

    period2 = request("GET", f"/api/nutrient_monitor/periods/{CYCLE}")[1]
    check("当前周期样品数变为 4", period2["样品数"] == 4, period2)
    report_now = request("GET", f"/api/assessment_report/{report_id}")[1]
    check("送审快照仍为分母 3", report_now["周期快照"]["样品数"] == 3, report_now["周期快照"])

    # 12) 评审详情区分后补样复核去向
    review = request("GET", f"/api/assessment_report/{report_id}/review")[1]
    check("评审详情含冻结快照分母 3", review["送审快照"]["样品数"] == 3, review)
    check("评审详情当前统计 4 条", review["当前周期统计"]["样品数"] == 4, review)
    late_rows = [s for s in review["后补样复核"] if s["编号"] == late_id]
    check("后补样待复核", bool(late_rows) and late_rows[0]["复核状态"] == "待复核", review["后补样复核"])
    check("差异说明指出后补样", any("后补样" in n for n in review["差异说明"]), review["差异说明"])

    # 13) 审查员复核后补样，冻结快照不变
    r = request("POST", f"/api/assessment_report/{report_id}/review",
                {"action": "复核后补样", "remark": "确认 A1 站补报零浓度实测有效"})[1]
    check("复核动作成功", r["ok"], r)
    review2 = request("GET", f"/api/assessment_report/{report_id}/review")[1]
    late_rows2 = [s for s in review2["后补样复核"] if s["编号"] == late_id]
    check("后补样变为已复核", late_rows2[0]["复核状态"] == "已复核", late_rows2)
    check("复核记录快照未变更", review2["复核记录"][0]["快照是否变更"] is False)
    check("复核后快照仍为 3 条", review2["送审快照"]["样品数"] == 3)
    r = request("POST", f"/api/assessment_report/{report_id}/review", {"action": "复核后补样"})[1]
    check("无待复核时拒绝重复操作", not r["ok"], r)

    # 14) 评价报告引用营养盐浓度走实际采样记录
    linked = [s for s in review2["关联采样记录"]
              if s["关联报告"] and s["关联报告"]["报告编号"] == report_id]
    check("周期采样记录均关联实际报告", len(linked) >= 4, review2["关联采样记录"])

    # 15) 基类口径：其他模块数值零必填同样修复
    r = post("data_calibration",
             {"仪器编号": "DATA-ZERO", "校准项目": "零点校准", "标准值": 0, "实测值": "0.0"})
    check("其他模块数值 0 必填通过", r["ok"], r)

    # 16) 空值拒收不进统计
    period3 = request("GET", f"/api/nutrient_monitor/periods/{CYCLE}")[1]
    check("空值拒收后样品数仍为 4", period3["样品数"] == 4, period3)

    # 17) 拒收台账独立接口
    rej = request("GET", "/api/nutrient_monitor/rejections")[1]
    check("拒收台账接口可查", len(rej["items"]) == 4, rej)

    # 18) 历史文本零的各种写法都解析为实测 0（用下一周期，不干扰上面分母断言）
    variants = ["0.00", " 0 ", "0.0 mg/L", "0毫克/升"]
    for idx, text in enumerate(variants):
        r = post("nutrient_monitor", {
            "监测站点": f"B{idx} 站", "硝酸盐浓度": text, "磷酸盐浓度": 0.05,
            "采样深度": "表层", "监测时间": f"2026-12-0{idx+1} 09:00",
        })
        check(f"文本零变体「{text}」解析为实测",
              r["ok"] and r["entry"]["硝酸盐浓度_实测值"] == 0.0, r)
    next_period = request("GET", "/api/nutrient_monitor/periods/2026-12")[1]
    check("文本零变体全部入统", next_period["零浓度样品数"] == len(variants), next_period)

    # 19) 空白周期
    empty = request("GET", "/api/nutrient_monitor/periods/2030-01")[1]
    check("空周期样品数为 0", empty["样品数"] == 0 and empty["硝酸盐平均"] is None, empty)

    # 20) CSV 导出包含零浓度样品
    status_code, csv_text = request_raw("GET", "/api/nutrient_monitor/export")
    check("CSV 导出成功", status_code == 200, status_code)
    check("CSV 含数值零样品行", "A1 站" in csv_text and ",0," in csv_text, csv_text[:200])

    # 21) 按站点过滤仍能查到零浓度样品
    query = urllib.parse.urlencode({"监测站点": "A1 站", "size": 200})
    flt = request("GET", f"/api/nutrient_monitor?{query}")[1]
    check("过滤 A1 站能查到零浓度样品",
          flt["total"] >= 2 and all(row["硝酸盐浓度_实测值"] == 0.0 for row in flt["items"]), flt)

    print()
    if failures:
        print(f"{len(failures)} 项失败：{failures}")
        return 1
    print("全部验收通过")
    return 0


if __name__ == "__main__":
    db_dir = tempfile.mkdtemp(prefix="nutrient_verify_")
    server = subprocess.Popen(
        [
            "/workspace/backend/.venv/bin/python", "-m", "uvicorn",
            "app.main:app", "--host", "127.0.0.1", "--port", str(PORT),
        ],
        cwd="/workspace/backend",
        env={**os.environ, "WORKBENCH_DB": os.path.join(db_dir, "verify.sqlite3")},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_health()
        exit_code = main()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
    sys.exit(exit_code)
