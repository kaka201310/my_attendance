"""打卡模块模型：流水、补卡、日报、月报。"""

from app.extensions import db

from .base import Created, Timed


class Punch(Created):
    __tablename__ = "att_punch"

    employee_id = db.Column(db.BigInteger, nullable=False)
    punch_time = db.Column(db.DateTime, nullable=False)
    punch_type = db.Column(db.String(16), nullable=False)
    method = db.Column(db.String(16), nullable=False, default="gps")
    latitude = db.Column(db.Numeric(10, 7))
    longitude = db.Column(db.Numeric(10, 7))
    location_name = db.Column(db.String(128))
    wifi_ssid = db.Column(db.String(128))
    device_id = db.Column(db.String(64))
    photo_url = db.Column(db.String(255))
    source = db.Column(db.String(16), nullable=False, default="normal")
    status = db.Column(db.String(16), nullable=False, default="valid")
    remark = db.Column(db.String(255))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id,
            "punch_time": self.punch_time.isoformat(sep=" "),
            "punch_type": self.punch_type, "method": self.method,
            "source": self.source, "status": self.status,
            "location_name": self.location_name,
        }


class PunchCorrect(Timed):
    __tablename__ = "att_punch_correct"

    employee_id = db.Column(db.BigInteger, nullable=False)
    punch_date = db.Column(db.Date, nullable=False)
    punch_type = db.Column(db.String(16), nullable=False)
    correct_time = db.Column(db.DateTime, nullable=False)
    reason = db.Column(db.String(500))
    status = db.Column(db.String(16), nullable=False, default="pending")
    approver_id = db.Column(db.BigInteger)
    approved_at = db.Column(db.DateTime)
    approve_comment = db.Column(db.String(500))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id,
            "date": self.punch_date.isoformat(), "punch_type": self.punch_type,
            "correct_time": self.correct_time.isoformat(sep=" "),
            "status": self.status, "reason": self.reason,
        }


class Daily(Timed):
    __tablename__ = "att_daily"

    employee_id = db.Column(db.BigInteger, nullable=False)
    stat_date = db.Column(db.Date, nullable=False)
    shift_id = db.Column(db.BigInteger)
    first_punch = db.Column(db.DateTime)
    last_punch = db.Column(db.DateTime)
    late_minutes = db.Column(db.Integer, nullable=False, default=0)
    early_minutes = db.Column(db.Integer, nullable=False, default=0)
    work_minutes = db.Column(db.Integer, nullable=False, default=0)
    absent_type = db.Column(db.String(16), nullable=False, default="none")
    leave_hours = db.Column(db.Numeric(6, 2), nullable=False, default=0)
    overtime_hours = db.Column(db.Numeric(6, 2), nullable=False, default=0)
    recalc_at = db.Column(db.DateTime)

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id,
            "date": self.stat_date.isoformat(), "shift_id": self.shift_id,
            "first_punch": self.first_punch.isoformat(sep=" ") if self.first_punch else None,
            "last_punch": self.last_punch.isoformat(sep=" ") if self.last_punch else None,
            "late_minutes": self.late_minutes, "early_minutes": self.early_minutes,
            "work_minutes": self.work_minutes, "absent_type": self.absent_type,
            "leave_hours": float(self.leave_hours),
            "overtime_hours": float(self.overtime_hours),
        }


class Monthly(Timed):
    __tablename__ = "att_monthly"

    employee_id = db.Column(db.BigInteger, nullable=False)
    stat_month = db.Column(db.String(7), nullable=False)
    work_days = db.Column(db.Numeric(6, 2), nullable=False, default=0)
    actual_days = db.Column(db.Numeric(6, 2), nullable=False, default=0)
    late_times = db.Column(db.Integer, nullable=False, default=0)
    early_times = db.Column(db.Integer, nullable=False, default=0)
    absent_days = db.Column(db.Numeric(6, 2), nullable=False, default=0)
    leave_hours = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    overtime_hours = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    compoff_hours = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    remark = db.Column(db.String(500))
    recalc_at = db.Column(db.DateTime)

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id, "month": self.stat_month,
            "work_days": float(self.work_days), "actual_days": float(self.actual_days),
            "late_times": self.late_times, "early_times": self.early_times,
            "absent_days": float(self.absent_days),
            "leave_hours": float(self.leave_hours),
            "overtime_hours": float(self.overtime_hours),
            "compoff_hours": float(self.compoff_hours),
        }
