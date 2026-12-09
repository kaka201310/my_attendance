"""按天假单与额度重放：混提、FEFO 跨批次、单天删除。"""

from datetime import date

from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models.leave import LeaveGrant, LeaveRequest, LeaveRequestDay
from app.modules.leave import balance
from app.modules.leave.service import create, decide, delete_day


class Admin:
    id = 999
    data_scope = "all"


def _seed_grants(employee_id, type_id):
    db.session.add_all([
        LeaveGrant(employee_id=employee_id, type_id=type_id, source="carryover",
              source_year=2026, granted_hours=8,
              valid_from=date(2026, 12, 1), valid_to=date(2026, 12, 20), status="active"),
        LeaveGrant(employee_id=employee_id, type_id=type_id, source="annual",
              source_year=2026, granted_hours=20,
              valid_from=date(2026, 12, 1), valid_to=date(2026, 12, 31), status="active"),
    ])
    db.session.commit()


def test_replay_fefo_and_single_day_delete():
    app = create_app()
    emp, day_a, day_b = 9001, date(2026, 12, 18), date(2026, 12, 22)
    with app.app_context():
        comp = balance.comp_type_id()
        _seed_grants(emp, comp)

        req = create(emp, {"days": [
            {"type_id": comp, "leave_date": day_a.isoformat(), "hours": 5},
            {"type_id": comp, "leave_date": day_b.isoformat(), "hours": 5},
        ]})
        assert req["duration_hours"] == 10

        _grants, remaining, _used, frozen = balance.replay(emp, comp)
        assert [float(v) for v in remaining.values()] == [3.0, 15.0]
        assert [float(v) for v in frozen.values()] == [5.0, 5.0]

        decide(req["id"], 1, "approve")
        first = db.session.scalar(
            select(LeaveRequestDay).where(LeaveRequestDay.request_id == req["id"])
            .order_by(LeaveRequestDay.leave_date)
        )
        assert first.approved_at is not None

        delete_day(first.id, Admin(), "测试删天")
        _grants, remaining2, used2, _frozen2 = balance.replay(emp, comp)
        assert [float(v) for v in remaining2.values()] == [8.0, 15.0]
        assert [float(v) for v in used2.values()] == [0.0, 5.0]

        deleted = db.session.get(LeaveRequestDay, first.id)
        assert deleted.status == "deleted"
        assert deleted.deleted_by == Admin.id
        assert deleted.approved_at is not None

        db.session.execute(LeaveGrant.__table__.delete().where(LeaveGrant.employee_id == emp))
        db.session.execute(LeaveRequestDay.__table__.delete().where(LeaveRequestDay.employee_id == emp))
        db.session.execute(LeaveRequest.__table__.delete().where(LeaveRequest.employee_id == emp))
        db.session.commit()


def test_delete_last_day_cancels_request():
    app = create_app()
    emp, day = 9002, date(2026, 12, 17)
    with app.app_context():
        comp = balance.comp_type_id()
        _seed_grants(emp, comp)
        baseline = balance.available(emp, comp, day)
        req = create(emp, {"days": [
            {"type_id": comp, "leave_date": day.isoformat(), "hours": 2},
        ]})
        assert balance.available(emp, comp, day) == baseline - 2
        delete_day(req["days"][0]["id"], Admin(), "撤销唯一一天")
        request = db.session.get(LeaveRequest, req["id"])
        assert request.status == "cancelled"
        assert balance.available(emp, comp, day) == baseline

        db.session.execute(LeaveGrant.__table__.delete().where(LeaveGrant.employee_id == emp))
        db.session.execute(LeaveRequestDay.__table__.delete().where(LeaveRequestDay.employee_id == emp))
        db.session.execute(LeaveRequest.__table__.delete().where(LeaveRequest.employee_id == emp))
        db.session.commit()
