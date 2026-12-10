"""请假模块模型：假别、额度授予批次、请假审批容器、按天明细。

额度真相来自 lv_grant（授予）与 lv_request_day（使用）两张事实表，
余额由 balance.py 按 leave_date 重放推导，不存储可变汇总列。
"""

from sqlalchemy import select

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


class LeaveGrant(Timed):
    """一笔额度授予；granted_hours 与有效期写入后不修改。"""

    __tablename__ = "lv_grant"

    employee_id = db.Column(db.BigInteger, nullable=False)
    type_id = db.Column(db.BigInteger, nullable=False)
    source = db.Column(db.String(16), nullable=False, default="annual")
    source_year = db.Column(db.SmallInteger, nullable=False)
    granted_hours = db.Column(db.Numeric(8, 2), nullable=False)
    valid_from = db.Column(db.Date, nullable=False)
    valid_to = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="active")
    remark = db.Column(db.String(200))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id, "type_id": self.type_id,
            "source": self.source, "source_year": self.source_year,
            "granted_hours": float(self.granted_hours),
            "valid_from": self.valid_from.isoformat(),
            "valid_to": self.valid_to.isoformat(),
            "status": self.status, "remark": self.remark,
        }


class LeaveRequest(Timed):
    """审批容器：只保留员工与审批状态，业务字段全在 lv_request_day。"""

    __tablename__ = "lv_request"

    request_no = db.Column(db.String(20), unique=True)
    employee_id = db.Column(db.BigInteger, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")
    approver_id = db.Column(db.BigInteger)
    approved_at = db.Column(db.DateTime)
    approve_comment = db.Column(db.String(500))

    def to_dict(self, fields=None):
        days = db.session.scalars(
            select(LeaveRequestDay)
            .where(LeaveRequestDay.request_id == self.id)
            .order_by(LeaveRequestDay.leave_date, LeaveRequestDay.id)
        ).all()
        active = [d for d in days if d.status == "active"]
        first = active[0] if active else (days[0] if days else None)
        start = min((d.leave_date for d in active), default=None)
        end = max((d.leave_date for d in active), default=None)
        return {
            "id": self.id, "request_no": self.request_no, "employee_id": self.employee_id,
            "status": self.status, "approver_id": self.approver_id,
            "created_at": self.created_at.isoformat(sep=" ") if self.created_at else None,
            "approved_at": self.approved_at.isoformat(sep=" ") if self.approved_at else None,
            "approve_comment": self.approve_comment,
            "type_ids": sorted({d.type_id for d in active}),
            "start_date": start.isoformat() if start else None,
            "end_date": end.isoformat() if end else None,
            "duration_hours": float(sum((d.hours for d in active), 0)),
            "reason": first.reason if first else None,
            "days": [d.to_dict() for d in days],
        }


class LeaveRequestDay(Timed):
    """按天假单实体：承载全部业务字段，支持单天删除。"""

    __tablename__ = "lv_request_day"

    request_id = db.Column(db.BigInteger, nullable=False)
    employee_id = db.Column(db.BigInteger, nullable=False)
    type_id = db.Column(db.BigInteger, nullable=False)
    leave_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)
    hours = db.Column(db.Numeric(6, 2), nullable=False)
    period = db.Column(db.String(16), nullable=False, default="full")
    reason = db.Column(db.String(500))
    attachment_ids = db.Column(db.String(512))
    status = db.Column(db.String(16), nullable=False, default="active")
    approved_at = db.Column(db.DateTime)
    deleted_at = db.Column(db.DateTime)
    deleted_by = db.Column(db.BigInteger)
    delete_reason = db.Column(db.String(200))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "request_id": self.request_id,
            "employee_id": self.employee_id,             "type_id": self.type_id,
            "leave_date": self.leave_date.isoformat(),
            "start_time": self.start_time.isoformat(sep=" ") if self.start_time else None,
            "end_time": self.end_time.isoformat(sep=" ") if self.end_time else None,
            "hours": float(self.hours), "period": self.period,
            "reason": self.reason, "status": self.status,
            "approved_at": self.approved_at.isoformat(sep=" ") if self.approved_at else None,
            "deleted_at": self.deleted_at.isoformat(sep=" ") if self.deleted_at else None,
            "deleted_by": self.deleted_by, "delete_reason": self.delete_reason,
        }
