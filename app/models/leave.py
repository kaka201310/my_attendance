"""请假模块模型：假别、余额、请假单。"""

from app.extensions import db

from .base import Base, Timed


class LeaveType(Base):
    __tablename__ = "lv_type"

    code = db.Column(db.String(32), nullable=False, unique=True)
    name = db.Column(db.String(64), nullable=False)
    paid = db.Column(db.SmallInteger, nullable=False, default=0)
    need_balance = db.Column(db.SmallInteger, nullable=False, default=1)
    unit = db.Column(db.String(16), nullable=False, default="hour")
    max_hours = db.Column(db.Numeric(8, 2))
    color = db.Column(db.String(16), default="#67c23a")
    status = db.Column(db.SmallInteger, nullable=False, default=1)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    def to_dict(self, fields=None):
        return {
            "id": self.id, "code": self.code, "name": self.name,
            "paid": bool(self.paid), "need_balance": bool(self.need_balance),
            "unit": self.unit, "max_hours": float(self.max_hours) if self.max_hours else None,
        }


class LeaveBalance(Base):
    __tablename__ = "lv_balance"

    employee_id = db.Column(db.BigInteger, nullable=False)
    type_id = db.Column(db.BigInteger, nullable=False)
    year = db.Column(db.SmallInteger, nullable=False)
    total_hours = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    used_hours = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    frozen_hours = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    updated_at = db.Column(
        db.DateTime, server_default=db.func.now(), onupdate=db.func.now()
    )

    @property
    def remaining(self):
        from app.common.utils import D

        return D(self.total_hours) - D(self.used_hours) - D(self.frozen_hours)

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id,
            "type_id": self.type_id, "year": self.year,
            "total_hours": float(self.total_hours),
            "used_hours": float(self.used_hours),
            "frozen_hours": float(self.frozen_hours),
            "remaining_hours": float(self.remaining),
        }


class LeaveRequest(Timed):
    __tablename__ = "lv_request"

    employee_id = db.Column(db.BigInteger, nullable=False)
    type_id = db.Column(db.BigInteger, nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    duration_hours = db.Column(db.Numeric(6, 2), nullable=False)
    reason = db.Column(db.String(500))
    attachment_ids = db.Column(db.String(512))
    status = db.Column(db.String(16), nullable=False, default="pending")
    approver_id = db.Column(db.BigInteger)
    approved_at = db.Column(db.DateTime)
    approve_comment = db.Column(db.String(500))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id, "type_id": self.type_id,
            "start_time": self.start_time.isoformat(sep=" "),
            "end_time": self.end_time.isoformat(sep=" "),
            "duration_hours": float(self.duration_hours),
            "status": self.status, "reason": self.reason,
        }
