"""打卡业务：打卡采集、补卡、日报与月报查询。"""

from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

from sqlalchemy import select

from app.common.errors import BadRequestError, NotFoundError
from app.common.security import scoped_employee_ids
from app.common.utils import D, now, parse_date, parse_dt
from app.domain import approval, events
from app.domain.attendance import recalc_range
from app.domain.report import recalc_month
from app.extensions import db
from app.models.org import Employee
from app.models.punch import Daily, Monthly, Punch, PunchCorrect
from app.models.schedule import Group


def _distance_meters(lat1, lon1, lat2, lon2):
    """GPS 球面距离（米）。"""
    lat1, lon1, lat2, lon2 = map(radians, [float(lat1), float(lon1), float(lat2), float(lon2)])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    value = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * 6371000 * asin(sqrt(value))


def _resolve_employee(employee_id, user):
    from app.common.security import own_employee_id

    target = employee_id or own_employee_id(user)
    if target is None:
        raise BadRequestError("当前账号未绑定员工档案")
    return target


def create_punch(data, user):
    employee_id = _resolve_employee(data.get("employee_id"), user)
    punch_type = data.get("punch_type", "in")
    method = data.get("method", "gps")
    moment = parse_dt(data["punch_time"]) if data.get("punch_time") else now()

    # 60 秒内同类型打卡幂等，避免重复提交产生脏数据
    recent = db.session.scalar(
        select(Punch).where(
            Punch.employee_id == employee_id,
            Punch.punch_type == punch_type,
            Punch.punch_time.between(moment - timedelta(seconds=60),
                                     moment + timedelta(seconds=60)),
        )
    )
    if recent:
        return recent.to_dict()

    status = "valid"
    employee = db.session.get(Employee, employee_id)
    group = db.session.get(Group, employee.group_id) if employee else None
    if (method == "gps" and group and group.radius_meters and group.latitude
            and group.longitude and data.get("latitude") and data.get("longitude")):
        distance = _distance_meters(data["latitude"], data["longitude"],
                                    group.latitude, group.longitude)
        if distance > group.radius_meters:
            status = "invalid"

    punch = Punch(
        employee_id=employee_id, punch_time=moment, punch_type=punch_type,
        method=method, latitude=data.get("latitude"), longitude=data.get("longitude"),
        location_name=data.get("location_name"), wifi_ssid=data.get("wifi_ssid"),
        device_id=data.get("device_id"), photo_url=data.get("photo_url"),
        source="normal", status=status,
    )
    db.session.add(punch)
    db.session.flush()
    events.mark_daily_dirty(employee_id, [moment.date()])
    db.session.commit()
    return punch.to_dict()


def punch_query(user, employee_id=None, start=None, end=None):
    query = select(Punch)
    if employee_id:
        query = query.where(Punch.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(Punch.employee_id.in_(visible or [-1]))
    if start:
        query = query.where(Punch.punch_time >= parse_dt(start))
    if end:
        query = query.where(Punch.punch_time <= parse_dt(end))
    return query.order_by(Punch.punch_time.desc())


def create_correction(employee_id, data):
    if not data.get("date") or not data.get("correct_time") or not data.get("punch_type"):
        raise BadRequestError("date / correct_time / punch_type 必填")
    correction = PunchCorrect(
        employee_id=employee_id,
        punch_date=parse_date(data["date"]),
        punch_type=data["punch_type"],
        correct_time=parse_dt(data["correct_time"]),
        reason=data.get("reason"), status="pending",
    )
    db.session.add(correction)
    db.session.commit()
    return correction.to_dict()


def correction_query(user, employee_id=None, status=None):
    query = select(PunchCorrect)
    if employee_id:
        query = query.where(PunchCorrect.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(PunchCorrect.employee_id.in_(visible or [-1]))
    if status:
        query = query.where(PunchCorrect.status == status)
    return query.order_by(PunchCorrect.id.desc())


def decide_correction(correction_id, approver_id, action, comment=None):
    correction = db.session.get(PunchCorrect, correction_id)
    if correction is None:
        raise NotFoundError("补卡单不存在")

    def apply():
        punch = Punch(
            employee_id=correction.employee_id,
            punch_time=correction.correct_time,
            punch_type=correction.punch_type,
            method="manual", source="correction", status="valid",
            remark=f"补卡单 #{correction.id}",
        )
        db.session.add(punch)
        db.session.flush()
        events.mark_daily_dirty(correction.employee_id, [correction.punch_date])

    approval.decide(correction, "punch_correct", action, approver_id, comment,
                    on_approved=apply)
    db.session.commit()
    return correction.to_dict()


def daily_query(user, employee_id=None, start=None, end=None):
    query = select(Daily)
    if employee_id:
        query = query.where(Daily.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(Daily.employee_id.in_(visible or [-1]))
    if start:
        query = query.where(Daily.stat_date >= parse_date(start))
    if end:
        query = query.where(Daily.stat_date <= parse_date(end))
    return query.order_by(Daily.stat_date.desc())


def monthly_query(user, month=None, employee_id=None):
    query = select(Monthly)
    if month:
        query = query.where(Monthly.stat_month == month)
    if employee_id:
        query = query.where(Monthly.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(Monthly.employee_id.in_(visible or [-1]))
    return query.order_by(Monthly.stat_month.desc(), Monthly.employee_id)


def recalc(data, user):
    if data.get("month"):
        month = parse_date(data["month"] + "-01")
        count = recalc_month(data.get("employee_id"), month.year, month.month)
        db.session.commit()
        return {"monthly": count}
    start = parse_date(data["start"]) if data.get("start") else parse_date("2000-01-01")
    end = parse_date(data["end"]) if data.get("end") else now().date()
    count = recalc_range(data.get("employee_id"), start, end)
    db.session.commit()
    return {"daily": count}
