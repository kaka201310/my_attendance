"""同一员工请假/加班时间段重叠校验。"""

from datetime import date

import pytest

from app import create_app
from app.common.errors import ConflictError
from app.extensions import db
from app.models.leave import LeaveGrant, LeaveRequest, LeaveRequestDay
from app.models.overtime import OvertimeRequest, OvertimeRequestDay
from app.modules.leave.service import create as create_leave
from app.modules.leave.service import decide as decide_leave
from app.modules.overtime.service import create as create_ot
from sqlalchemy import text

EMP = 9100
DAY = date(2026, 12, 25)


class Admin:
    id = 999
    data_scope = "all"


@pytest.fixture
def app():
    app = create_app()
    with app.app_context():
        # 清理该测试员工的历史数据
        for table in (LeaveGrant, LeaveRequestDay, LeaveRequest, OvertimeRequestDay, OvertimeRequest):
            db.session.execute(table.__table__.delete().where(table.employee_id == EMP))
        db.session.execute(text(
            "DELETE FROM wf_approval WHERE biz_id IN (SELECT id FROM lv_request WHERE employee_id = :e) "
            "AND biz_type = 'leave'"
        ), {"e": EMP})
        db.session.execute(text(
            "DELETE FROM wf_approval WHERE biz_id IN (SELECT id FROM ot_request WHERE employee_id = :e) "
            "AND biz_type = 'overtime'"
        ), {"e": EMP})
        db.session.add(LeaveGrant(
            employee_id=EMP, type_id=4, source="annual", source_year=2026,
            granted_hours=40, valid_from=date(2026, 12, 1), valid_to=date(2026, 12, 31),
            status="active",
        ))
        db.session.commit()
    return app


def _leave(start, end, reason="重叠测试"):
    return create_leave(EMP, {
        "days": [{"type_id": 4, "leave_date": DAY.isoformat(),
                  "start_time": f"{DAY} {start}:00", "end_time": f"{DAY} {end}:00",
                  "hours": 2, "reason": reason}],
    })


def _ot(start, end, reason="重叠测试"):
    return create_ot(EMP, {
        "start_time": f"{DAY} {start}:00", "end_time": f"{DAY} {end}:00",
        "reason": reason, "ot_type": "workday",
    })


def test_leave_overlap_rejected(app):
    with app.app_context():
        first = _leave("09:00", "11:00")
        assert first["status"] == "pending"

        # 部分重叠
        with pytest.raises(ConflictError, match="重叠"):
            _leave("10:00", "12:00")
        # 完全包含
        with pytest.raises(ConflictError, match="重叠"):
            _leave("08:00", "12:00")
        # 首尾相接不算重叠
        adjacent = _leave("11:00", "12:00")
        assert adjacent["status"] == "pending"
        # 不相交
        separate = _leave("14:00", "16:00")
        assert separate["status"] == "pending"


def test_leave_approved_blocks_and_cancel_releases(app):
    with app.app_context():
        first = _leave("09:00", "11:00")
        decide_leave(first["id"], 1, "approve")
        with pytest.raises(ConflictError, match="重叠"):
            _leave("10:00", "12:00")

        # 管理员删除已通过单据的明细后释放时间段
        from app.modules.leave.service import delete_day
        delete_day(first["days"][0]["id"], Admin(), "释放时间段")
        released = _leave("10:00", "12:00")
        assert released["status"] == "pending"


def test_overtime_overlap_rejected(app):
    with app.app_context():
        first = _ot("18:00", "20:00")
        assert first["status"] == "pending"
        with pytest.raises(ConflictError, match="重叠"):
            _ot("19:00", "21:00")
        adjacent = _ot("20:00", "21:00")
        assert adjacent["status"] == "pending"


def test_intra_submission_overlap_rejected(app):
    with app.app_context():
        with pytest.raises(ConflictError, match="提交内部"):
            create_leave(EMP, {"days": [
                {"type_id": 4, "leave_date": DAY.isoformat(),
                 "start_time": f"{DAY} 09:00:00", "end_time": f"{DAY} 11:00:00",
                 "hours": 1, "reason": "内部重叠"},
                {"type_id": 4, "leave_date": DAY.isoformat(),
                 "start_time": f"{DAY} 10:00:00", "end_time": f"{DAY} 12:00:00",
                 "hours": 1, "reason": "内部重叠"},
            ]})
