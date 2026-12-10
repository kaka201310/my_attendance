"""端到端冒烟测试：登录 -> 排班 -> 打卡 -> 请假 -> 加班 -> 报表。"""

import os
from datetime import date, timedelta

from app import create_app
from app.domain.events import process_domain_events
from app.extensions import db
from sqlalchemy import text

DAY = date.today().isoformat()
MONTH = date.today().strftime("%Y-%m")
TEST_ADMIN_PASSWORD = os.getenv("TEST_ADMIN_PASSWORD")


def purge_requests(keyword="测试"):
    """清理历史测试生成的单据，避免时间段重叠校验因累积数据误判。

    仅清理事由含「测试」字样的单据，不影响演示/手工录入数据。
    """
    app = create_app()
    with app.app_context():
        for prefix, biz, event in (("lv", "leave", None), ("ot", "overtime", "overtime_compoff")):
            ids = [r[0] for r in db.session.execute(text(
                f"SELECT DISTINCT request_id FROM {prefix}_request_day WHERE reason LIKE :r"
            ), {"r": f"%{keyword}%"}).fetchall()]
            if not ids:
                continue
            marks = ",".join(str(i) for i in ids)
            db.session.execute(text(
                f"DELETE FROM wf_approval WHERE biz_type = :b AND biz_id IN ({marks})"
            ), {"b": biz})
            if event:
                db.session.execute(text(
                    f"DELETE FROM att_domain_event WHERE event_type = :e AND ref_id IN ({marks})"
                ), {"e": event})
            db.session.execute(text(f"DELETE FROM {prefix}_request_day WHERE request_id IN ({marks})"))
            db.session.execute(text(f"DELETE FROM {prefix}_request WHERE id IN ({marks})"))
        db.session.commit()


def login_as_admin(client):
    assert TEST_ADMIN_PASSWORD, "Set TEST_ADMIN_PASSWORD for the test database admin."
    return client.post("/api/auth/login", json={
        "username": "admin", "password": TEST_ADMIN_PASSWORD,
    })


def test_full_flow():
    purge_requests()
    app = create_app()
    client = app.test_client()

    response = login_as_admin(client)
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["code"] == 0

    assert client.get("/api/auth/me").get_json()["code"] == 0

    employees = client.get("/api/employees").get_json()
    assert employees["data"]["total"] >= 1
    employee_id = employees["data"]["items"][0]["id"]

    assert client.get("/api/shifts").get_json()["code"] == 0
    schedules = client.get(f"/api/schedules?employee_id={employee_id}").get_json()
    assert schedules["data"]["total"] >= 1

    punch = client.post("/api/punches", json={
        "employee_id": employee_id, "punch_type": "in", "method": "gps",
        "punch_time": f"{DAY} 09:05:00",
    }).get_json()
    assert punch["code"] == 0, punch

    daily = client.get(f"/api/daily?employee_id={employee_id}").get_json()
    assert daily["data"]["total"] >= 1

    leave = client.post("/api/leave-requests", json={
        "employee_id": employee_id,
        "days": [{"type_id": 2, "leave_date": DAY, "hours": 2, "reason": "测试请假"}],
    }).get_json()
    assert leave["code"] == 0, leave
    leave_id = leave["data"]["id"]
    assert client.post(f"/api/leave-requests/{leave_id}/approve",
                       json={"action": "approve"}).get_json()["code"] == 0

    overtime = client.post("/api/overtime-requests", json={
        "employee_id": employee_id,
        "start_time": f"{DAY} 18:00:00", "end_time": f"{DAY} 20:00:00",
        "reason": "测试加班",
    }).get_json()
    assert overtime["code"] == 0, overtime
    ot_id = overtime["data"]["id"]
    assert client.post(f"/api/overtime-requests/{ot_id}/approve",
                       json={"action": "approve"}).get_json()["code"] == 0

    assert client.get(f"/api/compoff?employee_id={employee_id}").get_json()["code"] == 0
    assert client.post("/api/daily/recalc", json={"month": MONTH}).get_json()["code"] == 0
    monthly = client.get(f"/api/monthly?employee_id={employee_id}").get_json()
    assert monthly["data"]["total"] >= 1

    export = client.get(f"/api/reports/export?month={MONTH}")
    assert export.status_code == 200
    assert export.data[:2] == b"PK"


def test_swap_and_correction_flow():
    client = create_app().test_client()
    assert login_as_admin(client).get_json()["code"] == 0

    employee_id = client.get("/api/employees").get_json()["data"]["items"][0]["id"]

    swap = client.post("/api/shift-swaps", json={
        "employee_id": employee_id, "date": DAY,
        "from_shift_id": 1, "to_shift_id": 2, "reason": "测试调班",
    }).get_json()
    assert swap["code"] == 0, swap
    result = client.post(f"/api/shift-swaps/{swap['data']['id']}/approve",
                         json={"action": "approve"}).get_json()
    assert result["code"] == 0, result

    correction = client.post("/api/punch-corrections", json={
        "employee_id": employee_id, "date": DAY, "punch_type": "out",
        "correct_time": f"{DAY} 18:10:00", "reason": "测试补卡",
    }).get_json()
    assert correction["code"] == 0, correction
    result = client.post(f"/api/punch-corrections/{correction['data']['id']}/approve",
                         json={"action": "approve"}).get_json()
    assert result["code"] == 0, result

    punches = client.get(f"/api/punches?employee_id={employee_id}").get_json()
    assert any(p["source"] == "correction" for p in punches["data"]["items"])


def test_v2_calendar_template_and_recognition():
    """v2 模型：日历判定、模板排班、审批认定与单一调休账本。"""
    purge_requests()
    app = create_app()
    client = app.test_client()
    assert login_as_admin(client).get_json()["code"] == 0

    # 工作日历：周末日期应判定为 weekend
    saturday = date.today() + timedelta(days=(5 - date.today().weekday()) % 7)
    cal = client.get(f"/api/calendar?start={saturday}&end={saturday}").get_json()
    assert cal["code"] == 0 and len(cal["data"]) == 1
    assert cal["data"][0]["day_type"] == "weekend"

    saved = client.post("/api/calendar", json={"items": [
        {"date": saturday.isoformat(), "day_type": "makeup_work", "remark": "调休上班"},
    ]}).get_json()
    assert saved["code"] == 0 and saved["data"]["changed"] == 1
    client.post("/api/calendar", json={"items": [
        {"date": saturday.isoformat(), "day_type": "weekend"},
    ]})

    # 模板套用：生成的排班带有完整时间点
    templates = client.get("/api/templates").get_json()
    assert templates["code"] == 0 and templates["data"]
    template_id = templates["data"][0]["id"]
    start = date.today() + timedelta(days=30)
    generated = client.post("/api/schedules/generate", json={
        "group_id": 1, "start": start.isoformat(),
        "end": (start + timedelta(days=6)).isoformat(),
        "template_id": template_id, "employee_ids": [1],
    }).get_json()
    assert generated["code"] == 0, generated
    assert generated["data"]["source"] == "template"

    schedules = client.get(
        f"/api/schedules?employee_id=1&start={start}&end={start + timedelta(days=6)}"
    ).get_json()
    assert schedules["data"]["items"]
    assert all(row["shift_start"] and row["shift_end"] for row in schedules["data"]["items"])

    # 加班：日历判定类型 + 审批认定工时写入单一账本
    ot = client.post("/api/overtime-requests", json={
        "employee_id": 1,
        "start_time": f"{saturday} 18:00:00",
        "end_time": f"{saturday} 20:00:00",
        "reason": "v2 认定测试",
    }).get_json()
    assert ot["code"] == 0, ot
    ot_id = ot["data"]["id"]
    assert ot["data"]["ot_type"] in ("weekend", "makeup_work")

    # 先消费前序测试遗留的调休事件，避免计入本次增量
    with app.app_context():
        process_domain_events()

    before = client.get("/api/leave-balances?employee_id=1").get_json()["data"]
    before_comp = sum(float(r["remaining_hours"]) for r in before if r["type_name"] == "调休")

    approved = client.post(f"/api/overtime-requests/{ot_id}/approve", json={
        "action": "approve", "actual_hours": 1.5, "comp_hours": 2,
        "work_content": "版本发布值守",
    }).get_json()
    assert approved["code"] == 0, approved
    assert approved["data"]["actual_hours"] == 1.5
    assert approved["data"]["comp_hours"] == 2
    assert approved["data"]["work_content"] == "版本发布值守"

    # 调休入账已改为领域事件，测试环境 worker 关闭，这里手动消费一次
    with app.app_context():
        done, failed = process_domain_events()
        assert done >= 1 and failed == 0

    after = client.get("/api/leave-balances?employee_id=1").get_json()["data"]
    after_comp = sum(float(r["remaining_hours"]) for r in after if r["type_name"] == "调休")
    assert round(after_comp - before_comp, 2) == 2.0

    legacy = client.get("/api/compoff?employee_id=1").get_json()
    assert legacy["code"] == 0 and legacy["data"]
