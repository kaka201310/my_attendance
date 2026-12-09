"""考勤规则引擎：由排班 + 有效打卡 + 已通过审批推导考勤日报。"""

from datetime import datetime, timedelta

from sqlalchemy import select

from app.common.utils import D, daterange, money, now
from app.extensions import db
from app.models.leave import LeaveRequest, LeaveRequestDay
from app.models.org import Employee
from app.models.overtime import OvertimeRequest, OvertimeRequestDay
from app.models.punch import Daily, Punch
from app.models.schedule import Group, Schedule, Shift


def shift_bounds(day, shift):
    """把班次时刻展开为当日完整时间点，跨天班次顺延一天。"""
    start = datetime.combine(day, shift.start_time)
    end_day = day + timedelta(days=1) if shift.cross_day else day
    return start, datetime.combine(end_day, shift.end_time)


def expected_bounds(day, shift, schedule=None):
    """优先使用排班冗余时间点，解决跨天班次的归属日问题。"""
    if schedule and schedule.shift_start and schedule.shift_end:
        return schedule.shift_start, schedule.shift_end
    return shift_bounds(day, shift)


def _rule(group, name, default):
    """组级配置始终覆盖班次，形成 组 > 班次 > 默认 的优先级。"""
    return getattr(group, name, default) if group else default


def penalties(first, last, expected_start, expected_end, shift, group=None):
    """迟到 / 早退分钟数，扣除弹性与容忍值。"""
    flexible = _rule(group, "flexible_minutes", shift.flexible_minutes)
    late_tolerance = _rule(group, "late_tolerance_minutes", shift.late_tolerance_minutes)
    early_tolerance = _rule(group, "early_tolerance_minutes", shift.early_tolerance_minutes)
    late = 0
    early = 0
    if first:
        minutes = (first - expected_start).total_seconds() // 60
        late = max(0, int(minutes) - flexible - late_tolerance)
    if last:
        minutes = (expected_end - last).total_seconds() // 60
        early = max(0, int(minutes) - flexible - early_tolerance)
    return late, early


def calculate_daily(employee_id, day):
    """计算并 upsert 单个员工单日的考勤日报；休息日返回 None。"""
    schedule = db.session.scalar(
        select(Schedule).where(
            Schedule.employee_id == employee_id,
            Schedule.schedule_date == day,
            Schedule.status != "cancelled",
        )
    )
    if schedule is None or schedule.shift_id is None:
        return None
    shift = db.session.get(Shift, schedule.shift_id)
    if shift is None:
        return None
    employee = db.session.get(Employee, employee_id)
    group = db.session.get(Group, employee.group_id) if employee else None

    expected_start, expected_end = expected_bounds(day, shift, schedule)
    window_start = expected_start - timedelta(hours=2)
    window_end = expected_end + timedelta(hours=4)

    punches = db.session.scalars(
        select(Punch).where(
            Punch.employee_id == employee_id,
            Punch.status == "valid",
            Punch.punch_time.between(window_start, window_end),
        ).order_by(Punch.punch_time)
    ).all()
    first = punches[0].punch_time if punches else None
    last = punches[-1].punch_time if punches else None

    work_minutes = 0
    if first and last:
        work_minutes = max(
            0, int((last - first).total_seconds() // 60) - shift.break_minutes
        )
    late, early = penalties(first, last, expected_start, expected_end, shift, group)

    leave_hours = money(sum(
        (D(row.hours) for row in db.session.scalars(
            select(LeaveRequestDay)
            .join(LeaveRequest, LeaveRequest.id == LeaveRequestDay.request_id)
            .where(
                LeaveRequestDay.employee_id == employee_id,
                LeaveRequestDay.leave_date == day,
                LeaveRequestDay.status == "active",
                LeaveRequest.status == "approved",
            )
        ).all()),
        D(0),
    ))

    ot_rows = db.session.scalars(
        select(OvertimeRequestDay)
        .join(OvertimeRequest, OvertimeRequest.id == OvertimeRequestDay.request_id)
        .where(
            OvertimeRequestDay.employee_id == employee_id,
            OvertimeRequestDay.work_date == day,
            OvertimeRequestDay.status == "active",
            OvertimeRequest.status == "approved",
        )
    ).all()
    overtime_hours = money(sum(
        (D(row.actual_hours if row.actual_hours is not None else row.hours) for row in ot_rows),
        D(0),
    ))

    expected_hours = D(shift.work_minutes) / D(60)
    absent_threshold = _rule(group, "absent_threshold_minutes", 240)
    if not first and not last and shift.work_minutes >= absent_threshold:
        absent_type = "none" if leave_hours >= expected_hours else "absent"
    elif not first or not last:
        absent_type = "none" if leave_hours >= expected_hours else "missing"
    elif late > 0:
        absent_type = "late"
    elif early > 0:
        absent_type = "early"
    else:
        absent_type = "none"

    daily = db.session.scalar(
        select(Daily).where(Daily.employee_id == employee_id, Daily.stat_date == day)
    )
    if daily is None:
        daily = Daily(employee_id=employee_id, stat_date=day)
        db.session.add(daily)

    daily.shift_id = schedule.shift_id
    daily.first_punch = first
    daily.last_punch = last
    daily.late_minutes = late
    daily.early_minutes = early
    daily.work_minutes = work_minutes
    daily.absent_type = absent_type
    daily.leave_hours = leave_hours
    daily.overtime_hours = overtime_hours
    daily.recalc_at = now()
    db.session.flush()
    return daily


def recalc_range(employee_id=None, start=None, end=None):
    """批量重算；不传 employee_id 时处理全部在职员工。

    只修改对象，不提交事务；由调用方决定何时 commit。
    """
    if employee_id:
        ids = [employee_id]
    else:
        ids = db.session.scalars(select(Employee.id).where(Employee.status == 1)).all()

    count = 0
    for emp_id in ids:
        for day in daterange(start, end):
            if calculate_daily(emp_id, day):
                count += 1
    return count
