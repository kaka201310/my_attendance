"""加班模块模型：审批容器 + 按天加班实体。

ot_request 只保留员工与审批状态；ot_request_day 承载全部业务字段，
支持单天删除与留痕。日报认定工时与调休折算均来自按天实体。
"""

from sqlalchemy import select

from app.extensions import db

from .base import Timed


class OvertimeRequest(Timed):
    """加班审批容器：支持一次混提多天，业务字段全在 ot_request_day。"""

    __tablename__ = "ot_request"

    request_no = db.Column(db.String(20), unique=True)
    employee_id = db.Column(db.BigInteger, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")
    approver_id = db.Column(db.BigInteger)
    approved_at = db.Column(db.DateTime)
    approve_comment = db.Column(db.String(500))

    def to_dict(self, fields=None):
        days = db.session.scalars(
            select(OvertimeRequestDay)
            .where(OvertimeRequestDay.request_id == self.id)
            .order_by(OvertimeRequestDay.work_date, OvertimeRequestDay.id)
        ).all()
        active = [d for d in days if d.status == "active"]
        first = active[0] if active else (days[0] if days else None)
        return {
            "id": self.id, "request_no": self.request_no, "employee_id": self.employee_id,
            "status": self.status, "approver_id": self.approver_id,
            "created_at": self.created_at.isoformat(sep=" ") if self.created_at else None,
            "approved_at": self.approved_at.isoformat(sep=" ") if self.approved_at else None,
            "approve_comment": self.approve_comment,
            "date": first.work_date.isoformat() if first else None,
            "start_time": first.start_time.isoformat(sep=" ") if first else None,
            "end_time": first.end_time.isoformat(sep=" ") if first else None,
            "hours": float(sum((d.hours for d in active), 0)),
            "ot_type": first.ot_type if first else None,
            "compensation": first.compensation if first else None,
            "actual_hours": float(first.actual_hours) if first and first.actual_hours is not None else None,
            "comp_hours": float(first.comp_hours) if first and first.comp_hours is not None else None,
            "work_content": first.work_content if first else None,
            "reason": first.reason if first else None,
            "days": [d.to_dict() for d in days],
        }


class OvertimeRequestDay(Timed):
    """按天加班实体：承载全部业务字段，支持单天删除。"""

    __tablename__ = "ot_request_day"

    request_id = db.Column(db.BigInteger, nullable=False)
    employee_id = db.Column(db.BigInteger, nullable=False)
    work_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    hours = db.Column(db.Numeric(6, 2), nullable=False)
    ot_type = db.Column(db.String(16), nullable=False)
    compensation = db.Column(db.String(16), nullable=False, default="compoff")
    actual_hours = db.Column(db.Numeric(6, 2))
    comp_hours = db.Column(db.Numeric(6, 2))
    work_content = db.Column(db.String(500))
    attachment_ids = db.Column(db.Text)
    reason = db.Column(db.String(500))
    status = db.Column(db.String(16), nullable=False, default="active")
    approved_at = db.Column(db.DateTime)
    deleted_at = db.Column(db.DateTime)
    deleted_by = db.Column(db.BigInteger)
    delete_reason = db.Column(db.String(200))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "request_id": self.request_id,
            "employee_id": self.employee_id,
            "work_date": self.work_date.isoformat(),
            "date": self.work_date.isoformat(),
            "start_time": self.start_time.isoformat(sep=" "),
            "end_time": self.end_time.isoformat(sep=" "),
            "hours": float(self.hours), "ot_type": self.ot_type,
            "compensation": self.compensation,
            "actual_hours": float(self.actual_hours) if self.actual_hours is not None else None,
            "comp_hours": float(self.comp_hours) if self.comp_hours is not None else None,
            "work_content": self.work_content, "reason": self.reason,
            "status": self.status,
            "approved_at": self.approved_at.isoformat(sep=" ") if self.approved_at else None,
            "deleted_at": self.deleted_at.isoformat(sep=" ") if self.deleted_at else None,
            "deleted_by": self.deleted_by, "delete_reason": self.delete_reason,
        }
