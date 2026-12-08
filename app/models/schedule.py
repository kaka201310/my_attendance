"""排班模块模型：考勤组、班次、排班表、调班单。"""

from app.extensions import db

from .base import Created, Timed


class WorkCalendar(Created):
    __tablename__ = "work_calendar"

    cal_date = db.Column(db.Date, nullable=False, unique=True)
    day_type = db.Column(db.String(16), nullable=False, default="workday")
    holiday_name = db.Column(db.String(64))
    remark = db.Column(db.String(255))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "date": self.cal_date.isoformat(),
            "day_type": self.day_type, "holiday_name": self.holiday_name,
            "remark": self.remark,
        }


class Group(Timed):
    __tablename__ = "att_group"

    name = db.Column(db.String(128), nullable=False)
    department_id = db.Column(db.BigInteger)
    workday_type = db.Column(db.String(32), nullable=False, default="mon_fri")
    workdays = db.Column(db.String(32))
    location_name = db.Column(db.String(128))
    latitude = db.Column(db.Numeric(10, 7))
    longitude = db.Column(db.Numeric(10, 7))
    radius_meters = db.Column(db.Integer, nullable=False, default=0)
    wifi_ssid = db.Column(db.String(128))
    punch_methods = db.Column(db.String(128), nullable=False, default="gps,wifi,qr")
    need_photo = db.Column(db.SmallInteger, nullable=False, default=0)
    # 规则下沉到考勤组：优先级 组 > 班次 > 全局默认
    flexible_minutes = db.Column(db.Integer, nullable=False, default=5)
    late_tolerance_minutes = db.Column(db.Integer, nullable=False, default=0)
    early_tolerance_minutes = db.Column(db.Integer, nullable=False, default=0)
    absent_threshold_minutes = db.Column(db.Integer, nullable=False, default=240)
    min_overtime_minutes = db.Column(db.Integer, nullable=False, default=30)
    max_overtime_hours_day = db.Column(db.Numeric(4, 2), nullable=False, default=4)
    max_overtime_hours_month = db.Column(db.Numeric(5, 2), nullable=False, default=36)
    status = db.Column(db.SmallInteger, nullable=False, default=1)

    def to_dict(self, fields=None):
        return {
            "id": self.id, "name": self.name, "department_id": self.department_id,
            "workday_type": self.workday_type, "workdays": self.workdays,
            "radius_meters": self.radius_meters, "punch_methods": self.punch_methods,
            "flexible_minutes": self.flexible_minutes,
            "late_tolerance_minutes": self.late_tolerance_minutes,
            "early_tolerance_minutes": self.early_tolerance_minutes,
            "min_overtime_minutes": self.min_overtime_minutes,
            "max_overtime_hours_day": float(self.max_overtime_hours_day or 0),
            "max_overtime_hours_month": float(self.max_overtime_hours_month or 0),
        }


class Shift(Timed):
    __tablename__ = "att_shift"

    name = db.Column(db.String(64), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    cross_day = db.Column(db.SmallInteger, nullable=False, default=0)
    break_minutes = db.Column(db.Integer, nullable=False, default=0)
    work_minutes = db.Column(db.Integer, nullable=False, default=480)
    flexible_minutes = db.Column(db.Integer, nullable=False, default=0)
    late_tolerance_minutes = db.Column(db.Integer, nullable=False, default=0)
    early_tolerance_minutes = db.Column(db.Integer, nullable=False, default=0)
    color = db.Column(db.String(16), default="#409eff")
    status = db.Column(db.SmallInteger, nullable=False, default=1)

    def to_dict(self, fields=None):
        return {
            "id": self.id, "name": self.name,
            "start_time": self.start_time.strftime("%H:%M"),
            "end_time": self.end_time.strftime("%H:%M"),
            "cross_day": bool(self.cross_day),
            "break_minutes": self.break_minutes,
            "work_minutes": self.work_minutes,
            "flexible_minutes": self.flexible_minutes,
            "color": self.color,
        }


class Schedule(Timed):
    __tablename__ = "att_schedule"

    employee_id = db.Column(db.BigInteger, nullable=False)
    schedule_date = db.Column(db.Date, nullable=False)
    shift_id = db.Column(db.BigInteger)
    shift_start = db.Column(db.DateTime)
    shift_end = db.Column(db.DateTime)
    group_id = db.Column(db.BigInteger)
    source = db.Column(db.String(16), nullable=False, default="generate")
    status = db.Column(db.String(16), nullable=False, default="normal")
    remark = db.Column(db.String(255))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id,
            "date": self.schedule_date.isoformat(), "shift_id": self.shift_id,
            "shift_start": self.shift_start.isoformat(sep=" ") if self.shift_start else None,
            "shift_end": self.shift_end.isoformat(sep=" ") if self.shift_end else None,
            "source": self.source, "status": self.status, "remark": self.remark,
        }


class ScheduleSegment(Timed):
    """排班时段明细：排班生成时物化的时段快照，休息段显式记录。"""

    __tablename__ = "att_schedule_segment"

    schedule_id = db.Column(db.BigInteger, nullable=False)
    employee_id = db.Column(db.BigInteger, nullable=False)
    schedule_date = db.Column(db.Date, nullable=False)
    group_id = db.Column(db.BigInteger)
    segment_no = db.Column(db.SmallInteger, nullable=False)
    segment_type = db.Column(db.String(16), nullable=False)
    plan_start = db.Column(db.DateTime, nullable=False)
    plan_end = db.Column(db.DateTime, nullable=False)
    plan_minutes = db.Column(db.Integer, nullable=False, default=0)
    is_paid = db.Column(db.SmallInteger, nullable=False, default=1)
    source = db.Column(db.String(16), nullable=False, default="generate")
    status = db.Column(db.String(16), nullable=False, default="normal")
    remark = db.Column(db.String(255))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "schedule_id": self.schedule_id,
            "employee_id": self.employee_id,
            "date": self.schedule_date.isoformat(),
            "segment_no": self.segment_no, "segment_type": self.segment_type,
            "plan_start": self.plan_start.isoformat(sep=" "),
            "plan_end": self.plan_end.isoformat(sep=" "),
            "plan_minutes": self.plan_minutes, "is_paid": bool(self.is_paid),
            "source": self.source, "status": self.status,
        }


class ScheduleTemplate(Timed):
    __tablename__ = "schedule_template"

    name = db.Column(db.String(64), nullable=False)
    cycle_days = db.Column(db.Integer, nullable=False, default=7)
    status = db.Column(db.SmallInteger, nullable=False, default=1)

    def to_dict(self, fields=None):
        return {"id": self.id, "name": self.name,
                "cycle_days": self.cycle_days, "status": self.status}


class ScheduleTemplateItem(Created):
    __tablename__ = "schedule_template_item"

    template_id = db.Column(db.BigInteger, nullable=False)
    day_index = db.Column(db.Integer, nullable=False)
    shift_id = db.Column(db.BigInteger)
    is_rest = db.Column(db.SmallInteger, nullable=False, default=0)

    def to_dict(self, fields=None):
        return {"id": self.id, "template_id": self.template_id,
                "day_index": self.day_index, "shift_id": self.shift_id,
                "is_rest": bool(self.is_rest)}


class ShiftSwap(Timed):
    __tablename__ = "att_shift_swap"

    applicant_id = db.Column(db.BigInteger, nullable=False)
    target_employee_id = db.Column(db.BigInteger)
    swap_date = db.Column(db.Date, nullable=False)
    from_shift_id = db.Column(db.BigInteger)
    to_shift_id = db.Column(db.BigInteger)
    reason = db.Column(db.String(500))
    status = db.Column(db.String(16), nullable=False, default="pending")
    approver_id = db.Column(db.BigInteger)
    approved_at = db.Column(db.DateTime)
    approve_comment = db.Column(db.String(500))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "applicant_id": self.applicant_id,
            "target_employee_id": self.target_employee_id,
            "date": self.swap_date.isoformat(),
            "from_shift_id": self.from_shift_id, "to_shift_id": self.to_shift_id,
            "status": self.status, "reason": self.reason,
        }
