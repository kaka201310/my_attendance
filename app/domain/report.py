"""月度汇总：从日报与调休余额聚合，避免实时全表扫描。"""

import calendar
from datetime import date

from sqlalchemy import select

from app.common.utils import D, money, now
from app.extensions import db
from app.models.org import Employee
from app.models.leave import LeaveBalance, LeaveType
from app.models.punch import Daily, Monthly
from app.models.schedule import Schedule


def recalc_month(employee_id=None, year=None, month=None):
    """重算指定月份；不传 employee_id 时处理全部在职员工。

    只修改对象，不提交事务；由调用方决定何时 commit。
    """
    today = date.today()
    year = year or today.year
    month = month or today.month
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])

    if employee_id:
        ids = [employee_id]
    else:
        ids = db.session.scalars(select(Employee.id).where(
            Employee.status == 1
        )).all()

    count = 0
    for emp_id in ids:
        schedules = db.session.scalars(
            select(Schedule).where(
                Schedule.employee_id == emp_id,
                Schedule.schedule_date.between(first, last),
                Schedule.shift_id.is_not(None),
                Schedule.status != "cancelled",
            )
        ).all()
        dailies = db.session.scalars(
            select(Daily).where(
                Daily.employee_id == emp_id,
                Daily.stat_date.between(first, last),
            )
        ).all()

        comp_type_id = db.session.scalar(
            select(LeaveType.id).where(LeaveType.code == "compoff")
        )
        compoff = db.session.scalar(
            select(LeaveBalance).where(
                LeaveBalance.employee_id == emp_id,
                LeaveBalance.type_id == comp_type_id,
                LeaveBalance.year == year,
            )
        ) if comp_type_id else None
        record = db.session.scalar(
            select(Monthly).where(
                Monthly.employee_id == emp_id, Monthly.stat_month == first.strftime("%Y-%m")
            )
        )
        if record is None:
            record = Monthly(employee_id=emp_id, stat_month=first.strftime("%Y-%m"))
            db.session.add(record)

        record.work_days = money(D(len(schedules)))
        record.actual_days = money(D(sum(1 for d in dailies if d.work_minutes > 0)))
        record.late_times = sum(1 for d in dailies if d.late_minutes > 0)
        record.early_times = sum(1 for d in dailies if d.early_minutes > 0)
        record.absent_days = money(D(sum(
            1 for d in dailies if d.absent_type in ("absent", "missing")
        )))
        record.leave_hours = money(sum((D(d.leave_hours) for d in dailies), D(0)))
        record.overtime_hours = money(sum((D(d.overtime_hours) for d in dailies), D(0)))
        record.compoff_hours = money(D(compoff.total_hours) if compoff else D(0))
        record.recalc_at = now()
        count += 1

    return count
